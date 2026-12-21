"""Only expose PAL chat. Never auto-approve requests for filesystem access."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        params=StdioServerParameters(command=str(Path(sys.executable).with_name("pal-mcp-server.exe")),
            cwd=tmp,env={"GEMINI_API_KEY":os.environ["GEMINI_API_KEY"],
                         "DISABLED_TOOLS":"clink","PYTHONUTF8":"1"})
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                await session.initialize()
                names={t.name for t in (await session.list_tools()).tools}
                if "clink" in names or "chat" not in names:
                    raise RuntimeError("PAL-työkaluja ei voitu rajata.")
                print("PAL valmis. Vain chat käytössä. Älä anna salaisuuksia.")
                model=input("PALin tukema Gemini-malli: ").strip()
                while prompt:=input("Kysymys (tyhjä lopettaa): ").strip():
                    result=await session.call_tool("chat",{"prompt":prompt,"model":model})
                    print("\n".join(t.text for t in result.content if t.type=="text"))


if __name__=="__main__":
    asyncio.run(main())
