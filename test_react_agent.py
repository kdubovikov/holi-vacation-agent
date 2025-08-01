"""Test script for the ReAct vacation agent."""

import os
from react_vacation_agent import ReactVacationAgent
from dotenv import load_dotenv
import logging

load_dotenv()

logging.basicConfig(level=logging.INFO)


def test_agent_conversation():
    """Test a sample conversation with the agent."""

    # Set up OpenRouter API key (you'll need to set this)
    if not os.getenv("OPENROUTER_API_KEY"):
        print("⚠️  Warning: OPENROUTER_API_KEY not set. Using placeholder.")
        print(
            "Set your OpenRouter API key with: export OPENROUTER_API_KEY='sk-or-v1-your-key'"
        )
        print("Get one at: https://openrouter.ai/\n")

    try:
        agent = ReactVacationAgent()
        print("✅ ReAct Vacation Agent initialized successfully!\n")

        # Test conversation flow
        test_messages = [
            "Hello!",
            "I want to plan a vacation to Munich",
            "For August 10th to 16th, 4 people including 2 kids",
            "We'd like something family-friendly with a pool",
            "Can you search for properties?",
            "Tell me more about the first property",
        ]

        print("🧪 Testing conversation flow:")
        print("=" * 50)

        for i, message in enumerate(test_messages, 1):
            print(f"\n[Turn {i}] You: {message}")
            response = agent.chat(message, thread_id="test_conversation")
            print(f"[Turn {i}] Agent: {response}")

            # Add some spacing for readability
            if i < len(test_messages):
                print("-" * 30)

        print("\n✅ Test conversation completed successfully!")

    except Exception as e:
        print(f"❌ Error during testing: {e}")
        import traceback

        traceback.print_exc()


def test_preference_extraction():
    """Test how well the agent extracts preferences."""
    agent = ReactVacationAgent()

    test_cases = [
        "I want to go to Barcelona for a week in August with my family of 4",
        "Looking for a place in Munich, August 10-16, need something with pool and WiFi",
        "Malaga vacation, 2 adults and 2 kids, budget around $200 per night",
    ]

    print("\n🧪 Testing preference extraction:")
    print("=" * 50)

    for i, test_case in enumerate(test_cases, 1):
        print(f"\n[Test {i}] Input: {test_case}")
        response = agent.chat(test_case, thread_id=f"test_{i}")
        print(f"[Test {i}] Response: {response[:150]}...")


if __name__ == "__main__":
    print("🏖️  ReAct Vacation Agent Test Suite")
    print("=" * 50)

    # Test basic initialization and conversation
    test_agent_conversation()

    # Test preference extraction
    test_preference_extraction()

    print("\n🎉 All tests completed!")
