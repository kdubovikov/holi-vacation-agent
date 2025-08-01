"""
Flask+HTMX Chat Interface for Vacation Agent
"""

from flask import Flask, render_template, request
import os
import uuid
from datetime import datetime
from src.vacation_agent.react_vacation_agent import ReactVacationAgent
from dotenv import load_dotenv
import markdown
import html

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")

# Initialize markdown processor
md = markdown.Markdown(extensions=['nl2br', 'fenced_code', 'tables'])

def format_message(content):
    """Format message content with markdown and proper escaping"""
    # Convert markdown to HTML (markdown library handles escaping)
    formatted_content = md.convert(content)
    # Reset markdown processor for next use
    md.reset()
    return formatted_content

# Initialize the vacation agent
agent = ReactVacationAgent()

# Store active sessions (in production, use Redis or database)
sessions = {}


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


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5001)
