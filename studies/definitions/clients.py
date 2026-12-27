"""Python MCP client cross-check. Only use the installed local executable."""
from __future__ import annotations
import asyncio, json, subprocess,sys
from importlib.metadata import version
from pathlib import Path
from mcp import ClientSession, StdioServerParameters, stdio_client

def cli(exe,*args):return json.loads(subprocess.check_output([exe,*args],timeout=30))
async def test(exe):
    async with stdio_client(StdioServerParameters(command=str(exe),args=['mcp'])) as streams:
        async with ClientSession(*streams) as client:
            d=await client.discover()
            v=d.model_dump(by_alias=True)['supportedVersions']
            tools=(await client.list_tools()).tools
            if [x.name for x in tools]!=[x['name'] for x in cli(exe,'list')['tools']]:
                raise AssertionError('Different listing')
            for t in tools:
                spec=cli(exe,'describe',t.name)
                args=spec['example'] if t.name!='first_use' else {'state':cli(exe,'call',t.name,'--demo')['state']}
                ans=await client.call_tool(t.name,args)
                raw=ans.model_dump(by_alias=True)
                if raw.get('isError') or raw.get('structuredContent')!=cli(exe,'call',t.name,'--json',json.dumps(args)):
                    raise AssertionError('Not equal: '+t.name)
    catalog=exe.resolve().parent.parent/'examples/tools/parcels.json'
    server=StdioServerParameters(command=str(exe),args=['mcp','--group','route','--catalog',str(catalog)])
    async with stdio_client(server) as streams:
        async with ClientSession(*streams) as client:
            await client.discover()
            route=[t.name for t in (await client.list_tools()).tools]
            if route!=['lookup_tool','tool_trial']:
                raise AssertionError('Route menu changed')
            async def call(name,args):
                response=(await client.call_tool(name,args)).model_dump(by_alias=True)
                if response.get('isError'):
                    raise AssertionError('Route failed')
                return response['structuredContent']
            index=await call(route[0],{})
            if len(index['index']['local'])!=3:
                raise AssertionError('Menu lost a name')
            search=await call(route[0],{'task':'parcel','limit':1})
            if search['leaders']!=2 or search['cutThroughTie'] is not True:
                raise AssertionError('Tie not reported')
            tool=(await call(route[0],{'tool':'parcel_info'}))['results'][0]
            if tool['inputSchema']!=json.loads(catalog.read_bytes())['tools'][0]['inputSchema']:
                raise AssertionError('Declaration changed')
            good={'id':'12','unit':'g'}
            for params,accepted in [({'id':'1'},False),(good,True)]:
                trial=await call(route[1],{'tool':tool['id'],'arguments':params})
                preview={'method':'tools/call','params':{'name':'parcel_info','arguments':good}} if accepted else None
                if (trial['invoked'] is not False or trial['input']['valid'] is not accepted or
                        trial['request']!=preview):
                    raise AssertionError('Wrong request preview')
    print(json.dumps({'client':'mcp','version':version('mcp'),'protocols':v,'checked':len(tools),'route_calls':5}))
if __name__=='__main__':asyncio.run(test(Path(sys.argv[1]).absolute()))
