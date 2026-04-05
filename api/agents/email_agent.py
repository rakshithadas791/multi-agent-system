import os
import asyncio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def handle_email(action: str, params: dict, user_id: str):
    """
    Sub-agent for handling email notifications using Gmail MCP.
    This agent acts as an MCP client that connects to the Gmail MCP server.
    """
    
    # Configure MCP server parameters for the Gmail server
    # This uses npx to run the official MCP Gmail server
    server_params = StdioServerParameters(
        command="npx",
        args=["-y", "@modelcontextprotocol/server-gmail"],
        env=os.environ.copy()
    )

    try:
        # Connect to the MCP server via stdio
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                # Initialize the session
                await session.initialize()

                if action in ("send", "send_email", "notify"):
                    recipient = params.get("to") or params.get("recipient")
                    subject = params.get("subject", "Notification from Multi-Agent System")
                    body = params.get("body") or params.get("message") or params.get("content")

                    if not recipient or not body:
                        return {"status": "error", "message": "Missing recipient or body"}

                    # Call the Gmail MCP 'send_message' tool
                    # Note: Arguments depend on the specific MCP server implementation
                    result = await session.call_tool("send_message", arguments={
                        "to": recipient,
                        "subject": subject,
                        "body": body
                    })
                    return {"status": "email_sent", "details": str(result)}

                elif action in ("list", "list_emails"):
                    query = params.get("query", "is:unread")
                    result = await session.call_tool("list_messages", arguments={
                        "q": query
                    })
                    return {"status": "success", "emails": str(result)}

                elif action in ("search", "search_emails"):
                    query = params.get("query")
                    if not query:
                        return {"status": "error", "message": "Missing search query"}
                    result = await session.call_tool("search_messages", arguments={
                        "q": query
                    })
                    return {"status": "success", "results": str(result)}

                elif action == "get":
                    message_id = params.get("id") or params.get("message_id")
                    if not message_id:
                        return {"status": "error", "message": "Missing message id"}
                    result = await session.call_tool("get_message", arguments={
                        "id": message_id
                    })
                    return {"status": "success", "email": str(result)}

                else:
                    return {"status": "unknown_action", "action": action}

    except Exception as e:
        # Log the error and return a failure status
        # In a real system, you'd want to handle specific exceptions like ConnectionError
        return {"status": "error", "message": f"MCP Error: {str(e)}"}
