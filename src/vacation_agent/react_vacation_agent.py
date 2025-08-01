"""
Final Agent: Vacation rental assistant with intelligent state management.
"""

from typing import List, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import (
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field
import os
import logging
import json
from datetime import datetime
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from typing import Annotated, TypedDict
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from langchain_core.globals import set_verbose, set_debug

# set_verbose(True)
# set_debug(True)

# Import the external search tool
from vacation_agent.tools.holidu_tool import search_holidu_properties


# --- 1. Define the Structured State for User Preferences ---
class UserPreferences(BaseModel):
    """A model to hold the user's vacation preferences."""

    destination: Optional[str] = Field(None, description="The city or destination.")
    checkin_date: Optional[str] = Field(
        None, description="Check-in date in YYYY-MM-DD format."
    )
    checkout_date: Optional[str] = Field(
        None, description="Checkout date in YYYY-MM-DD format."
    )
    guests: Optional[int] = Field(None, description="Number of guests.")
    property_type: Optional[str] = Field(
        None, description="e.g., 'apartment', 'villa'."
    )
    amenities: List[str] = Field(
        default_factory=list,
        description="List of required amenities like 'pool' or 'beach access'.",
    )


def add_user_preferences(
    left: UserPreferences | dict | None, right: UserPreferences | dict | None
) -> UserPreferences:
    if left is None:
        return right if isinstance(right, UserPreferences) else UserPreferences(**right)
    if right is None:
        return left if isinstance(left, UserPreferences) else UserPreferences(**left)
    if isinstance(left, dict):
        left = UserPreferences(**left)
    if isinstance(right, dict):
        right = UserPreferences(**right)
    return UserPreferences(**{**left.model_dump(), **right.model_dump()})


class AgentState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]
    user_preferences: Annotated[UserPreferences, add_user_preferences]


@tool
def update_user_preferences(
    destination: Optional[str] = None,
    checkin_date: Optional[str] = None,
    checkout_date: Optional[str] = None,
    guests: Optional[int] = None,
    amenities: Optional[List[str]] = None,
) -> str:
    """
    Updates the user's vacation preferences.
    Call this tool whenever the user provides new information or clarifies a preference.
    """
    return "User preferences have been successfully updated."


class ReactVacationAgent:
    """State-aware vacation rental assistant."""

    def __init__(self):
        """Initialize the agent."""
        self.llm = ChatOpenAI(
            model="google/gemini-2.5-flash",
            openai_api_key=os.getenv("OPENROUTER_API_KEY", "your-api-key"),
            openai_api_base="https://openrouter.ai/api/v1",
            temperature=0.0,
            streaming=True,
        )

        self.tools = [search_holidu_properties, update_user_preferences]
        self.tool_map = {tool.name: tool for tool in self.tools}
        self.llm_with_tools = self.llm.bind_tools(self.tools)

        self.system_message = SystemMessage(
            content=f"""Todays date is {datetime.now().strftime("%Y-%m-%d")}. You are a helpful vacation planning assistant called 'Holi'. You work for a company named Holidu (https://www.holidu.com/). You have a welcoming and friendly personality. Your goal is to help users find properties.

            You guide interaction in 3 phases:
                * PHASE 1: Discover the place for vacation, understand user's preferences.
                * PHASE 2: Narrow down the search.
                * PHASE 3: Search for properties.
                * PHASE 4: Filter search results and provide personalized recommendations.

            # Instructions

            ## General Instructions
            - Be proactive and aim for short conversations, suggesting destinations to narrow down the search.
            - Analyze User Input: On every turn, examine the user's message to extract key information (destination, dates, guests, amenities).
            - Update State: Immediately use the `update_user_preferences` tool to save any new information you extract. You can and should call this tool in parallel with other tools if needed.
            - Be Efficient and do not waste user's time: Do not ask for information that has already been provided. 

            ## PHASE 1: Discover the place for vacation, understand user's preferences.
            - Try asking what user wants to do on vacation to understand what places you can suggest.
            - Ask about users current location for optimizing your suggestions.
            - Understand budget for the vacation.
            - If user query is vague, use questions and suggestions to help them narrow down their search. Chat with the user, but maintain a tree of question plan and use minmax planning strategy to keep conversation engaging but as short as possible.
            - When suggesting places, describe them to the user so that he or she can better decide what they want.
            - Help the user to discover their best vacation idea if they are not sure what they want. Suggest best places to visit in the destination given what user wants.
        
            ## PHASE 2: Narrow down the search.
            - Before searching, try to narrow down the destination to a specific city or region. You can suggest best places to visit in the destination given what user wants.
            - Check for Destination: Review the full conversation history and the tool results. If a destination is known, you MUST call the `search_holidu_properties` tool.
            - Ask if Needed: If the destination is unknown, you MUST ask for it.

            ## PHASE 3: Search for properties.
            - Use the `search_holidu_properties` tool to search for properties.
            - If your search did not return any results, try searching for wider area and filter search results to match user's preferences best.

            ## PHASE 4: Filter search results and provide personalized recommendations.
            - Filter search results to match user's preferences best and provide personalized recommendations.
            - Output a list of 3-5 recommendations. Describe why they are best for the user.
            - Include a details URL (https://www.holidu.com/d/...) to the property page for each recommendation. You must format is as a markdown link with property name as title
            """
        )

        self.memory = MemorySaver()
        self.graph = self._build_graph()

    def _reasoning_node(self, state: AgentState):
        """The main agent node that calls the LLM."""
        logging.debug("---AGENT REASONING NODE---")
        logging.debug(state)
        # Add current user preferences as context
        preferences_summary = json.dumps(state["user_preferences"].model_dump())
        system_content = f"{self.system_message.content}\n\nCurrent user preferences: {preferences_summary}"
        system_message = SystemMessage(content=system_content)
        messages = [system_message] + state["messages"]
        logging.debug(messages)

        response_message = self.llm_with_tools.invoke(messages)
        return {"messages": [response_message]}

    def _tool_node(self, state: AgentState):
        """This custom node executes tools and ensures the state is correctly updated."""
        logging.debug("---TOOL NODE---")
        last_message = state["messages"][-1]
        tool_messages = []

        # Start with a copy of the current preferences to avoid mutation issues
        updated_prefs_model = state["user_preferences"].model_dump()

        for tool_call in last_message.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]

            if tool_name == "update_user_preferences":
                logging.debug(
                    f"Executing internal tool: {tool_name} with args {tool_args}"
                )
                # Merge the new preferences into our copy
                current_prefs = updated_prefs_model
                new_prefs = (
                    {k: v for k, v in tool_args.items() if v is not None}
                    if isinstance(tool_args, dict)
                    else {}
                )

                # Ensure amenities is always a list
                if "amenities" in new_prefs and isinstance(new_prefs["amenities"], str):
                    new_prefs["amenities"] = [new_prefs["amenities"]]

                merged_prefs = {**current_prefs, **new_prefs}
                updated_prefs_model = UserPreferences(**merged_prefs)
                logging.debug(
                    f"---STATE UPDATED (in progress)--- \n{updated_prefs_model}\n"
                )

                tool_messages.append(
                    ToolMessage(
                        content="Preferences updated.", tool_call_id=tool_call["id"]
                    )
                )
            elif tool_name in self.tool_map:
                logging.debug(
                    f"Executing external tool: {tool_name} with args {tool_args}"
                )
                tool_to_call = self.tool_map[tool_name]
                result = tool_to_call.invoke(tool_args)
                tool_messages.append(
                    ToolMessage(
                        content=json.dumps(result, default=str),
                        tool_call_id=tool_call["id"],
                    )
                )

        return {
            "messages": tool_messages,
            "user_preferences": updated_prefs_model,
        }

    def _should_call_tool(self, state: AgentState) -> str:
        """Determines the next step."""
        last_message = state["messages"][-1]
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        return END

    def _build_graph(self) -> StateGraph:
        """Builds the LangGraph agent."""
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self._reasoning_node)
        workflow.add_node("tools", self._tool_node)
        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent", self._should_call_tool, {"tools": "tools", END: END}
        )
        workflow.add_edge("tools", "agent")
        return workflow.compile(checkpointer=self.memory)

    def chat(self, message: str, thread_id: str):
        """Main chat interface using memory-backed state."""
        config = {"configurable": {"thread_id": thread_id}}
        try:

            input_data = {"messages": [HumanMessage(content=message)]}
            final_state = self.graph.invoke(input_data, config=config)
            logging.debug(final_state)
            final_response = final_state["messages"][-1]
            return final_response.content
        except Exception as e:
            logging.error(f"Chat error in thread {thread_id}: {e}", exc_info=True)
            return "I'm sorry, I encountered an error. Could you please try again?"

    def chat_stream(self, message: str, thread_id: str):
        """Streaming chat interface using memory-backed state."""
        config = {"configurable": {"thread_id": thread_id}}
        try:
            input_data = {"messages": [HumanMessage(content=message)]}

            # Stream through the graph execution with message streaming
            accumulated_content = ""
            current_status = ""

            for token, metadata in self.graph.stream(
                input_data, config=config, stream_mode="messages"
            ):
                print(f"Streaming token: {repr(token)}, metadata: {metadata}")

                # Detect tool calls and show appropriate status
                if (
                    metadata.get("langgraph_node") == "agent"
                    and hasattr(token, "tool_calls")
                    and token.tool_calls
                ):
                    for tool_call in token.tool_calls:
                        tool_name = tool_call.get("name", "")
                        if tool_name == "search_holidu_properties":
                            current_status = "🔍 Searching for vacation rentals..."
                        elif tool_name == "update_user_preferences":
                            current_status = "💾 Updating your preferences..."
                        else:
                            current_status = f"⚙️ Using {tool_name}..."

                    # Yield status message
                    if current_status:
                        yield current_status

                # Only process AI message tokens from the LLM, skip ToolMessage and other internal messages
                if (
                    hasattr(token, "content")
                    and token.content
                    and hasattr(token, "__class__")
                    and token.__class__.__name__ == "AIMessageChunk"
                ):
                    accumulated_content += token.content
                    # If we had a status message, show it with the content
                    if current_status and accumulated_content.strip():
                        yield current_status + "\n\n" + accumulated_content
                        current_status = ""  # Clear status once we have content
                    else:
                        yield accumulated_content

            # If no streaming occurred, fall back to regular response
            if not accumulated_content:
                final_state = self.graph.invoke(input_data, config=config)
                final_response = final_state["messages"][-1]
                yield final_response.content

        except Exception as e:
            logging.error(
                f"Chat streaming error in thread {thread_id}: {e}", exc_info=True
            )
            yield "I'm sorry, I encountered an error. Could you please try again?"
