"""Paired offline FastMCP CodeMode runner. Only recording stubs are connected."""
from __future__ import annotations
import asyncio, json, sys
from importlib.metadata import version
from fastmcp import FastMCP,Client
from fastmcp.experimental.transforms.code_mode import CodeMode, Search, MontySandboxProvider
from fastmcp.tools import Tool,ToolResult

class Recorder(Tool):
    async def run(self,arguments):
        return ToolResult(content=[{'name':self.name,'arguments':arguments}])

def emit(out):
    print(json.dumps(out,ensure_ascii=True,allow_nan=False,separators=(',',':')),flush=True)
async def main():
    catalog=json.loads(sys.stdin.readline())['items']
    names={x['name']for x in catalog}
    if len(catalog)!=205 or len(names)!=len(catalog):raise ValueError('Expected the frozen 205-tool catalog')
    svc=FastMCP('local-choice-replay')
    for t in catalog:
        svc.add_tool(Recorder(name=t['name'],description=t.get('description'),parameters=t['inputSchema']))
    svc.add_transform(CodeMode(discovery_tools=[Search(default_detail='full',default_limit=3)],
        max_tool_calls=1,wall_clock_timeout_secs=8,sandbox_provider=MontySandboxProvider()))
    async with Client(svc) as client:
        meta=[{'name':t.name,'description':t.description,'inputSchema':t.input_schema} for t in await client.list_tools()]
        if [t['name'] for t in meta]!=['search','execute']:raise RuntimeError('Unexpected transform')
        emit({'meta':meta,'runtime':{pkg:version(pkg) for pkg in ('fastmcp','fastmcp-slim','pydantic-monty')}})
        while line:=sys.stdin.readline():
            d=json.loads(line)
            if set(d)=={'query'} and isinstance(d['query'],str) and len(d['query'])<=180:
                result=await client.call_tool('search',{'query':d['query'],'limit':3,'detail':'full'})
                text=result.content[0].text
                hits=json.loads(text) if text.lstrip().startswith('[') else []
                emitted=[x['name'] for x in hits]
                if not set(emitted)<=names or len(hits)>3:raise RuntimeError('Search left the catalog')
                emit({'names':emitted})
            elif set(d)=={'record'}:
                r=d['record']
                if set(r)!={'name','arguments'} or r['name'] not in names or not isinstance(r['arguments'],dict):
                    raise ValueError('Expected a listed call')
                # JSON is converted to plain Python data literals by repr. No supplied
                # source, credentials, external tools, filesystem or imports in the snippet.
                snippet='return await call_tool('+repr(r['name'])+', '+repr(r['arguments'])+')'
                result=await client.call_tool('execute',{'code':snippet},timeout=10)
                emit({'recorded':json.loads(result.content[0].text)==[r]})
            else:raise ValueError('Unexpected replay operation')
if __name__=='__main__':asyncio.run(main())
