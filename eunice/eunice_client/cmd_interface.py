import httpx
import sys
import asyncio
from config import SERVER_URL

async def show_menu_and_get_conversation_id():
    """Fetch recent conversations and ask user to select one or start new."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{SERVER_URL}/conversations?limit=5", timeout=5.0)
            if response.status_code == 200:
                data = response.json()
                conversations = data.get("conversations", [])
                
                print("\n1. Start a New Chat")
                for i, conv in enumerate(conversations, start=2):
                    snippet = conv["snippet"][:50] + ("..." if len(conv["snippet"]) > 50 else "")
                    print(f"{i}. Continue chat [{conv['created_at']}] (\"{snippet}\")")
                
                while True:
                    try:
                        choice = input("\nChoose (1): ").strip()
                        if not choice:
                            return None # Default to new chat
                        
                        idx = int(choice)
                        if idx == 1:
                            return None
                        elif 2 <= idx <= len(conversations) + 1:
                            return conversations[idx-2]["id"]
                        else:
                            print("Invalid choice. Try again.")
                    except ValueError:
                        print("Please enter a number.")
            else:
                return None
    except Exception:
        print("[Could not fetch previous conversations from server]")
        return None

async def chat_loop():
    print("====================================")
    print("          MINI EUNICE V1            ")
    print("====================================")
    print(f"Connecting to phone server at {SERVER_URL} via ADB/HTTP...")
    
    # Show menu to select or start conversation
    conversation_id = await show_menu_and_get_conversation_id()
    if conversation_id:
        print(f"\n[Resuming conversation #{conversation_id}]")
    else:
        print("\n[Starting new conversation]")
    
    while True:
        try:
            user_input = input("\nYou: ")
            if user_input.lower() in ["exit", "quit"]:
                print("Goodbye!")
                break
            if not user_input.strip():
                continue
                
            payload = {
                "message": user_input,
                "stream": True
            }
            if conversation_id:
                payload["conversation_id"] = conversation_id
                
            print("Eunice: ", end="", flush=True)
            
            # Send request to phone server
            async with httpx.AsyncClient() as client:
                async with client.stream("POST", f"{SERVER_URL}/chat", json=payload, timeout=60.0) as response:
                    
                    if response.status_code != 200:
                        print(f"\n[Error connecting to phone server: HTTP {response.status_code}]")
                        text = await response.aread()
                        print(text.decode())
                        continue
                    
                    if "X-Conversation-ID" in response.headers:
                        conversation_id = int(response.headers["X-Conversation-ID"])
                        
                    async for chunk in response.aiter_text():
                        print(chunk, end="", flush=True)
                        
            print() # Newline after response completes
                
        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"\n[Connection Error: Is the phone server running? ({e})]")

if __name__ == "__main__":
    asyncio.run(chat_loop())
