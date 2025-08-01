"""
Vacation rental assistant with intelligent state management.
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
from typing import Annotated, TypedDict
from langgraph.graph.message import add_messages

# set_verbose(True)
# set_debug(True)

# Import the external search tool
from vacation_agent.tools.holidu_tool import search_holidu_properties
from vacation_agent.prompts import VACATION_AGENT_SYSTEM_PROMPT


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
    """Reducer to merge preference objects together"""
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
    property_type: Optional[str] = None,
    amenities: Optional[List[str]] = None,
) -> str:
    """
    Updates the user's vacation preferences with the provided information.
    Call this tool whenever the user provides new information or clarifies a preference.
    This tool will automatically update the conversation state.
    """
    # This tool is handled specially in the tool node to update state
    # It's a small hack since tools are stateless in LangGraph, but we want
    # to update internal state. LLM fills the tool args with extrated preferences
    # and we update the state inside our tool node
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

        self.system_message = SystemMessage(content=VACATION_AGENT_SYSTEM_PROMPT)

        self.memory = MemorySaver()
        self.graph = self._build_graph()

    def _reasoning_node(self, state: AgentState):
        """The main agent node that calls the LLM."""
        logging.debug("---AGENT REASONING NODE---")
        logging.debug(state)

        # Get current preferences (these will be updated by the state manager)
        current_prefs = state.get("user_preferences", UserPreferences())

        # Add current user preferences as context
        preferences_summary = json.dumps(current_prefs.model_dump())
        system_content = f"{self.system_message.content}\n\nCurrent user preferences: {preferences_summary}"
        system_message = SystemMessage(content=system_content)
        messages = [system_message] + state["messages"]
        logging.debug(messages)

        response_message = self.llm_with_tools.invoke(messages)
        return {"messages": [response_message]}

    def _tool_node(self, state: AgentState):
        """Execute tools and handle state updates."""
        logging.debug("---TOOL NODE---")
        last_message = state["messages"][-1]
        tool_messages = []

        # Start with current preferences
        current_prefs = state.get("user_preferences", UserPreferences())
        updated_prefs = current_prefs

        for tool_call in last_message.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]

            if tool_name == "update_user_preferences":
                logging.debug(f"Updating user preferences with args: {tool_args}")

                # Merge new preferences
                current_dict = current_prefs.model_dump()
                for key, value in tool_args.items():
                    if value is not None:
                        if key == "amenities" and isinstance(value, str):
                            # Handle single amenity as list
                            current_dict[key] = [value]
                        else:
                            current_dict[key] = value

                updated_prefs = UserPreferences(**current_dict)
                logging.debug(f"Updated preferences: {updated_prefs}")

                tool_messages.append(
                    ToolMessage(
                        content="User preferences updated successfully.",
                        tool_call_id=tool_call["id"],
                    )
                )

            elif tool_name in self.tool_map:
                logging.debug(f"Executing tool: {tool_name} with args {tool_args}")
                tool_to_call = self.tool_map[tool_name]
                result = tool_to_call.invoke(tool_args)
                tool_messages.append(
                    ToolMessage(
                        content=json.dumps(result, default=str),
                        tool_call_id=tool_call["id"],
                    )
                )

        return {"messages": tool_messages, "user_preferences": updated_prefs}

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

    @staticmethod
    def _is_tool_call(metadata, token):
        return (
            metadata.get("langgraph_node") == "agent"
            and hasattr(token, "tool_calls")
            and token.tool_calls
        )

    @staticmethod
    def _is_ai_message(_metadata, token):
        return (
            hasattr(token, "content")
            and token.content
            and hasattr(token, "__class__")
            and token.__class__.__name__ == "AIMessageChunk"
        )

    @staticmethod
    def _get_status_from_tool_call(tool_calls) -> str | None:
        current_status = None

        for tool_call in tool_calls:
            tool_name = tool_call.get("name", "")
            if tool_name == "search_holidu_properties":
                current_status = "🔍 Searching for vacation rentals..."
            elif tool_name == "update_user_preferences":
                current_status = "💾 Updating your preferences..."
            else:
                current_status = f"⚙️ Using {tool_name}..."

        return current_status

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
                logging.debug(f"Streaming token: {repr(token)}, metadata: {metadata}")

                # Detect tool calls and show appropriate status
                if ReactVacationAgent._is_tool_call(metadata, token):
                    # Yield status message
                    if current_status := ReactVacationAgent._get_status_from_tool_call(
                        token.tool_calls
                    ):
                        yield current_status

                # Only process AI message tokens from the LLM, skip ToolMessage and other internal messages
                if ReactVacationAgent._is_ai_message(metadata, token):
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
