"""
Flask+HTMX Chat Interface for Vacation Agent
"""

from flask import Flask, render_template, request, Response
import os
import uuid
import json
from datetime import datetime
from vacation_agent.react_vacation_agent import ReactVacationAgent
from dotenv import load_dotenv
import markdown
import html

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")

# Initialize markdown processor
md = markdown.Markdown(extensions=["nl2br", "fenced_code", "tables"])


def format_message(content):
    """Format message content with markdown and proper escaping"""
    # Create a fresh markdown instance for each call to avoid state issues
    import markdown
    from markdown.extensions import attr_list

    # Custom extension to add target="_blank" to all links
    class BlankTargetExtension(markdown.Extension):
        def extendMarkdown(self, md):
            md.treeprocessors.register(BlankTargetTreeProcessor(md), "blank_target", 0)

    class BlankTargetTreeProcessor(markdown.treeprocessors.Treeprocessor):
        def run(self, root):
            for link in root.iter("a"):
                link.set("target", "_blank")
                link.set("rel", "noopener noreferrer")  # Security best practice

    fresh_md = markdown.Markdown(
        extensions=["nl2br", "fenced_code", "tables", BlankTargetExtension()]
    )
    formatted_content = fresh_md.convert(content)
    return formatted_content


# Initialize the vacation agent
agent = ReactVacationAgent()

# Store active sessions (in production, use Redis or database)
sessions = {}
completed_messages = set()  # Track completed message IDs


@app.route("/")
def index():
    """Main chat interface"""
    return render_template("index.html")


@app.route("/chat", methods=["POST"])
def chat():
    """Handle chat messages via HTMX"""
    user_message = request.form.get("message", "").strip()
    session_id = request.form.get("session_id")

    if not user_message:
        return ""

    # Create new session if needed
    if not session_id:
        session_id = str(uuid.uuid4())

    # Get or create thread_id for this session
    if session_id not in sessions:
        sessions[session_id] = {
            "thread_id": f"web-session-{uuid.uuid4().hex}",
            "created_at": datetime.now(),
        }

    thread_id = sessions[session_id]["thread_id"]

    try:
        # Get agent response
        agent_response = agent.chat(user_message, thread_id=thread_id)

        # Format messages with markdown
        formatted_user_message = html.escape(user_message)
        formatted_agent_response = format_message(agent_response)

        # Return HTML for both user and agent messages
        return f"""
        <div class="message user-message">
            <div class="message-content">
                <strong>You:</strong> {formatted_user_message}
            </div>
            <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
        </div>
        <div class="message agent-message">
            <div class="message-content">
                <strong>Holi:</strong> <div class="agent-response">{formatted_agent_response}</div>
            </div>
            <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
        </div>
        <input type="hidden" name="session_id" value="{session_id}">
        """
    except Exception as e:
        app.logger.error(f"Chat error: {e}")
        formatted_user_message = html.escape(user_message)
        return f"""
        <div class="message user-message">
            <div class="message-content">
                <strong>You:</strong> {formatted_user_message}
            </div>
            <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
        </div>
        <div class="message agent-message error">
            <div class="message-content">
                <strong>Holi:</strong> Sorry, I encountered an error. Please try again.
            </div>
            <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
        </div>
        <input type="hidden" name="session_id" value="{session_id}">
        """


@app.route("/chat-sse/<session_id>/<path:message>")
def chat_sse(session_id, message):
    """SSE endpoint for streaming chat responses"""
    import urllib.parse

    message = urllib.parse.unquote(message)
    msg_id = request.args.get("msg_id", "")

    print(
        f"SSE endpoint called with session_id: {session_id}, message: {message}, msg_id: {msg_id}"
    )

    # Check if this message was already completed
    if msg_id in completed_messages:
        print(f"Message {msg_id} already completed, returning 410 Gone")
        return Response("Message already completed", status=410)

    if session_id not in sessions:
        sessions[session_id] = {
            "thread_id": f"web-session-{uuid.uuid4().hex}",
            "created_at": datetime.now(),
        }

    thread_id = sessions[session_id]["thread_id"]
    print(f"Using thread_id: {thread_id}")

    def generate_sse():
        try:
            print(f"Starting SSE stream for message: {message}")
            final_formatted_chunk = ""
            for chunk in agent.chat_stream(message, thread_id=thread_id):
                final_formatted_chunk = format_message(chunk)
                print(f"SSE sending chunk length: {len(final_formatted_chunk)}")
                # SSE format for HTMX: event: message\ndata: <content>\n\n
                # For SSE, we need to escape only actual newlines in the data field, not in HTML content
                # Replace actual newlines with space to keep data on one line, but preserve HTML
                sse_safe_chunk = final_formatted_chunk.replace("\n", " ").replace(
                    "\r", " "
                )
                yield f"event: message\ndata: {sse_safe_chunk}\n\n"
            print(
                "SSE stream completed - marking message as completed and closing connection"
            )
            # Mark this message as completed to prevent reconnection
            completed_messages.add(msg_id)
            # Send out-of-band swap to replace the SSE listener with a regular div (no SSE attributes)
            final_content = final_formatted_chunk.replace("\n", " ").replace("\r", " ")
            yield f'event: message\ndata: <div class="agent-response" hx-swap-oob="outerHTML:[sse-connect]">{final_content}</div>\n\n'
        except Exception as e:
            app.logger.error(f"SSE Chat error: {e}", exc_info=True)
            yield f"event: message\ndata: Sorry, I encountered an error.\n\n"
            yield f"event: close\ndata: \n\n"

    return Response(
        generate_sse(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@app.route("/chat-stream", methods=["POST"])
def chat_stream():
    """Handle chat messages and setup SSE streaming"""
    user_message = request.form.get("message", "").strip()
    session_id = request.form.get("session_id")

    if not user_message:
        return ""

    # Create new session if needed
    if not session_id:
        session_id = str(uuid.uuid4())

    # Get or create thread_id for this session
    if session_id not in sessions:
        sessions[session_id] = {
            "thread_id": f"web-session-{uuid.uuid4().hex}",
            "created_at": datetime.now(),
        }

    formatted_user_message = html.escape(user_message)
    import urllib.parse

    encoded_message = urllib.parse.quote(user_message)
    # Add a unique message ID to prevent reconnection loops
    message_id = str(uuid.uuid4())

    # Return HTML that sets up SSE streaming
    return f"""
    <div class="message user-message">
        <div class="message-content">
            <strong>You:</strong> {formatted_user_message}
        </div>
        <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
    </div>
    <div class="message agent-message">
        <div class="message-content">
            <strong>Holi:</strong> 
            <div class="agent-response" 
                 hx-ext="sse" 
                 sse-connect="/chat-sse/{session_id}/{encoded_message}?msg_id={message_id}"
                 sse-swap="message"
                 sse-retry="0"
                 hx-swap="innerHTML">
                <span class="loading-dots">...</span>
            </div>
        </div>
        <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
    </div>
    <input type="hidden" name="session_id" value="{session_id}">
    """


@app.route("/new-session", methods=["POST"])
def new_session():
    """Start a new chat session"""
    session_id = str(uuid.uuid4())
    sessions[session_id] = {
        "thread_id": f"web-session-{uuid.uuid4().hex}",
        "created_at": datetime.now(),
    }

    # Initialize with greeting
    try:
        greeting = agent.chat("Hello", thread_id=sessions[session_id]["thread_id"])
        formatted_greeting = format_message(greeting)
        return f"""
        <div class="message agent-message">
            <div class="message-content">
                <strong>Holi:</strong> <div class="agent-response">{formatted_greeting}</div>
            </div>
            <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
        </div>
        <input type="hidden" name="session_id" value="{session_id}">
        """
    except Exception as e:
        app.logger.error(f"Greeting error: {e}")
        return f"""
        <div class="message agent-message">
            <div class="message-content">
                <strong>Holi:</strong> Hello! I'm Holi, your vacation planning assistant. How can I help you find the perfect getaway? 🏖️
            </div>
            <div class="message-time">{datetime.now().strftime("%H:%M")}</div>
        </div>
        <input type="hidden" name="session_id" value="{session_id}">
        """


def main():
    app.run(debug=True, host="0.0.0.0", port=5001)


if __name__ == "__main__":
    main()
