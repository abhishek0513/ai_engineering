# standard library imports
import os

# Third-party imports
from dotenv import load_dotenv
import ollama

# Local modules
from memory import list_chats, save_chat, load_chat
from tools import Tools, FUNCTION_NAME_TO_FUNCTION

load_dotenv()  # by default looks for .env file
ollama_host = os.getenv("host")
model_name = os.getenv("MODE")

client = ollama.Client(host=ollama_host)
print("Sending request to local model...")

messages = []

# Safety limit: the max number of model rounds for ONE user question
MAX_STEPS = 5
SYSTEM_PROMPT = {
        "role": "system",
        "content": (
            "You are a helpful, humble assistant for Zorvex Technologies employees. "
            "Answer general questions (programming, science, advice) from your own knowledge. "
            "Use get_current_time, get_city_weather and get_user_city only for the current time, the weather, or the user's city. "
            "For ANY question about Zorvex policies, benefits, leave, medical cover, HR, hiring, tech processes, incident reports or travel expenses, "
            "you MUST first call search_knowledge_base. "
            "Answer company questions ONLY from the text that search_knowledge_base returns. Do not use outside knowledge for company facts. "
            "After the answer, cite the source like (leave_policy.txt #3). "
            "If the returned text does not contain the answer, say exactly: I could not find this in the knowledge base. "
            "Keep answers under 100 words."  
        ),
    }
messages = [SYSTEM_PROMPT]

def stream_chat(history):
    stream = client.chat(
        model=model_name,
        messages=history,
        tools=Tools,
        stream=True,
    )

    full_response = ""
    tool_calls = []
    label_printed = False

    # Streaming started
    try:
        for chunk in stream:
            msg = chunk.message

            # 1. Content Streaming: Stream text chunks in real-time
            if msg.content:
                if not label_printed:
                    print("Assistant: ", end="", flush=True)
                    label_printed = True
                print(msg.content, end="", flush=True)
                full_response += msg.content

            # 2. Capture Tool Calls if requested by the model
            if msg.tool_calls:
                tool_calls = msg.tool_calls

    except KeyboardInterrupt:
        print("\n {Stopped By You}")
        tool_calls = []

    if label_printed:
        print()  # Move to the next line after the assistant's response

    return full_response, tool_calls


def build_tool_calls_payload(tool_calls):
    """
    Converts collected Ollama tool calls into the dict format
    expected inside an assistant history message.
    """
    payload = []
    for tool_call in tool_calls:
        tool_call_dict = {
            "type": "function",
            "function": {
                "name": tool_call.function.name,
                "arguments": tool_call.function.arguments,
            },
        }
        payload.append(tool_call_dict)
    return payload



##before the chat, offer them to resume the last chat
existing_chats = list_chats()
if existing_chats:
    last_chat = existing_chats[0]
    answer = input(f"Resume last chat '{last_chat['file_name']}'? (y/n): ")
    if answer.lower() == "y":
        data = load_chat(last_chat['file_name'])
        if data is not None:
            messages = [SYSTEM_PROMPT] + data ["messages"]
            file_name = last_chat['file_name']
            print(f"Resumed chat '{last_chat['file_name']}' with {len(messages)} messages.")
        else:
            print(f"Failed to load chat '{last_chat['file_name']}'. Starting a new chat.")
        
        
        
        
# Chat loop starts from here
while True:
    user_input = input("\nAbhishek: ")
    
    if user_input.lower() in ["exit", "quit", "bye", "goodbye"]:
        print("Exiting...")
        break

    messages.append(
        {
            "role": "user",
            "content": user_input
        }
    )

    # Chained Tool Calling with MAX_STEPS safety limit
    for step in range(MAX_STEPS):
        full_response, tool_calls = stream_chat(messages)

        if not tool_calls:
            break

        print(f"Model requested {len(tool_calls)} tool call(s) at step {step + 1}")

        # Append assistant message with tool calls request to history
        messages.append({
            "role": "assistant",
            "content": full_response,
            "tool_calls": build_tool_calls_payload(tool_calls)
        })

        # Execute each tool and append the result
        for tool_call in tool_calls:
            func_name = tool_call.function.name
            func_args = tool_call.function.arguments
            
            try:
                print(f" -> Running {func_name}({func_args})")
                fn = FUNCTION_NAME_TO_FUNCTION.get(func_name)
                if fn:
                    result = fn(**func_args)
                else:
                    result = f"Function {func_name} not found"
            except Exception as e:
                result = f"Error while running {func_name} : {e}"
            
            print(f"    ↳ Output: {result}")
            
            messages.append({
                "role": "tool",
                "content": str(result),
            })

    else:
        # Ran out of steps: The model never converged on a final answer
        fallback = "Sorry, I could not finish this within the step limit."
        messages.append({
            "role": "assistant",
            "content": fallback
        })
        print("Assistant: " + fallback)
        continue

    # Append final successful assistant response to history
    messages.append({
        "role": "assistant",
        "content": full_response
    })