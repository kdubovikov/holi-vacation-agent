from vacation_agent.react_vacation_agent import ReactVacationAgent
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)


def main():
    """Main function to run the command-line chat interface."""
    from dotenv import load_dotenv

    load_dotenv()
    logging.info("Vacation Agent Initialized! 🏖️")
    logging.info("Type 'quit' to exit.\n")
    agent = ReactVacationAgent()

    thread_id = "cli-session-" + os.urandom(4).hex()
    response = agent.chat("Hello", thread_id=thread_id)
    logging.info(f"\nAgent: {response}\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ["quit", "exit", "bye"]:
            logging.info("\nThanks for using the Vacation Agent! Have a great trip! 🌴")
            break
        if not user_input:
            continue
        response = agent.chat(user_input, thread_id=thread_id)
        logging.info(f"\nAgent: {response}\n")


if __name__ == "__main__":
    main()
