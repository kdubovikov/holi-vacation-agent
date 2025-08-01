"""
Flask+HTMX Chat Interface for Vacation Agent
"""

from flask import Flask, render_template, request, Response
import os
import uuid
from datetime import datetime
from vacation_agent.react_vacation_agent import ReactVacationAgent
from dotenv import load_dotenv
import markdown
import html
import urllib.parse
import logging

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")

# Initialize markdown processor
md = markdown.Markdown(extensions=["nl2br", "fenced_code", "tables"])


def format_message(content):
    """Format message content with markdown and proper escaping"""

    # Custom extension to add target="_blank" to all links so that they will open in new tabs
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


def generate_user_message_html(message: str, timestamp: str) -> str:
    """Generate HTML for user message"""
    escaped_message = html.escape(message)
    return f"""
        <div class="message user-message">
            <div class="message-content">
                <strong>You:</strong> {escaped_message}
            </div>
            <div class="message-time">{timestamp}</div>
        </div>"""


def generate_agent_message_html(
    content: str, timestamp: str, error: bool = False
) -> str:
    """Generate HTML for agent message"""
    error_class = " error" if error else ""
    return f"""
        <div class="message agent-message{error_class}">
            <div class="message-content">
                <strong>Holi:</strong> <div class="agent-response">{content}</div>
            </div>
            <div class="message-time">{timestamp}</div>
        </div>"""


def generate_session_input_html(session_id: str) -> str:
    """Generate hidden session input HTML"""
    return f'<input type="hidden" name="session_id" value="{session_id}">'


def generate_sse_streaming_html(
    user_message: str,
    session_id: str,
    encoded_message: str,
    message_id: str,
    timestamp: str,
) -> str:
    """Generate HTML for SSE streaming setup"""
    escaped_user_message = html.escape(user_message)
    return f"""
    <div class="message user-message">
        <div class="message-content">
            <strong>You:</strong> {escaped_user_message}
        </div>
        <div class="message-time">{timestamp}</div>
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
        <div class="message-time">{timestamp}</div>
    </div>
    {generate_session_input_html(session_id)}"""


agent = ReactVacationAgent()

# Store active sessions (in production, we would use Cache or DB)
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
        agent_response = agent.chat(user_message, thread_id=thread_id)
        formatted_agent_response = format_message(agent_response)
        timestamp = datetime.now().strftime("%H:%M")

        return (
            generate_user_message_html(user_message, timestamp)
            + generate_agent_message_html(formatted_agent_response, timestamp)
            + generate_session_input_html(session_id)
        )
    except Exception as e:
        app.logger.error(f"Chat error: {e}")
        timestamp = datetime.now().strftime("%H:%M")

        return (
            generate_user_message_html(user_message, timestamp)
            + generate_agent_message_html(
                "Sorry, I encountered an error. Please try again.",
                timestamp,
                error=True,
            )
            + generate_session_input_html(session_id)
        )


@app.route("/chat-sse/<session_id>/<path:message>")
def chat_sse(session_id, message):
    """SSE endpoint for streaming chat responses"""

    message = urllib.parse.unquote(message)
    msg_id = request.args.get("msg_id", "")

    logging.debug(
        f"SSE endpoint called with session_id: {session_id}, message: {message}, msg_id: {msg_id}"
    )

    # Check if this message was already completed
    if msg_id in completed_messages:
        logging.debug(f"Message {msg_id} already completed, returning 410 Gone")
        return Response("Message already completed", status=410)

    if session_id not in sessions:
        sessions[session_id] = {
            "thread_id": f"web-session-{uuid.uuid4().hex}",
            "created_at": datetime.now(),
        }

    thread_id = sessions[session_id]["thread_id"]
    logging.debug(f"Using thread_id: {thread_id}")

    def generate_sse():
        try:
            logging.debug(f"Starting SSE stream for message: {message}")
            final_formatted_chunk = ""
            for chunk in agent.chat_stream(message, thread_id=thread_id):
                final_formatted_chunk = format_message(chunk)
                logging.debug(f"SSE sending chunk length: {len(final_formatted_chunk)}")
                # SSE format for HTMX: event: message\ndata: <content>\n\n
                # For SSE, we need to escape only actual newlines in the data field, not in HTML content
                # Replace actual newlines with space to keep data on one line, but preserve HTML
                sse_safe_chunk = final_formatted_chunk.replace("\n", " ").replace(
                    "\r", " "
                )
                yield f"event: message\ndata: {sse_safe_chunk}\n\n"
            logging.debug(
                "SSE stream completed - marking message as completed and closing connection"
            )
            # Mark this message as completed to prevent reconnection
            completed_messages.add(msg_id)
            # Send out-of-band swap to replace the SSE listener with a regular div (no SSE attributes)
            final_content = final_formatted_chunk.replace("\n", " ").replace("\r", " ")
            yield f'event: message\ndata: <div class="agent-response" hx-swap-oob="outerHTML:[sse-connect]">{final_content}</div>\n\n'
        except Exception as e:
            app.logger.error(f"SSE Chat error: {e}", exc_info=True)
            yield "event: message\ndata: Sorry, I encountered an error.\n\n"
            yield "event: close\ndata: \n\n"

    return Response(
        generate_sse(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control",
            "X-Accel-Buffering": "no",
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

    encoded_message = urllib.parse.quote(user_message)
    message_id = str(uuid.uuid4())
    timestamp = datetime.now().strftime("%H:%M")

    return generate_sse_streaming_html(
        user_message, session_id, encoded_message, message_id, timestamp
    )


@app.route("/new-session", methods=["POST"])
def new_session():
    """Start a new chat session"""
    session_id = str(uuid.uuid4())
    sessions[session_id] = {
        "thread_id": f"web-session-{uuid.uuid4().hex}",
        "created_at": datetime.now(),
    }

    # Initialize with greeting
    timestamp = datetime.now().strftime("%H:%M")
    try:
        greeting = agent.chat("Hello", thread_id=sessions[session_id]["thread_id"])
        formatted_greeting = format_message(greeting)
        return generate_agent_message_html(
            formatted_greeting, timestamp
        ) + generate_session_input_html(session_id)
    except Exception as e:
        app.logger.error(f"Greeting error: {e}")
        default_greeting = "Hello! I'm Holi, your vacation planning assistant. How can I help you find the perfect getaway? 🏖️"
        return generate_agent_message_html(
            default_greeting, timestamp
        ) + generate_session_input_html(session_id)


def main():
    app.run(debug=True, host="0.0.0.0", port=5001)


if __name__ == "__main__":
    main()
