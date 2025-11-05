import os, json, sys
from openai import OpenAI
from dotenv import load_dotenv
from netmiko import ConnectHandler

# Add parent directory to path to import device_inventory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from device_inventory import devices

load_dotenv()

def _connect_and_run(ip, user, pwd, cmd):
    try:
        with ConnectHandler(
            device_type="cisco_xr", host=ip,
            username=user, password=pwd, port=22, timeout=30
        ) as net_connect:
            return net_connect.send_command(cmd, read_timeout=60)
    except Exception as e:
        return f"❌ Error: {e}"

def _list_devices():
    return "\n".join([f"{n} — {i['ip']}" for n,i in devices.items()])

def _show_version(dev): 
    i=devices.get(dev); 
    return _connect_and_run(i["ip"],i["username"],i["password"],"show version") if i else f"{dev} not found"

def _show_interfaces(dev): 
    i=devices.get(dev)
    return _connect_and_run(i["ip"],i["username"],i["password"],"show interfaces") if i else f"{dev} not found"

def _run_command(dev,cmd):
    if any(x in cmd.lower() for x in ["configure","reload","commit","shutdown"]):
        return "⚠️ Refused risky command"
    i=devices.get(dev)
    return _connect_and_run(i["ip"],i["username"],i["password"],cmd) if i else f"{dev} not found"

class AINetworkAgent:
    def __init__(self):
        self.client=OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.hist=[]
    def tools(self):
        return [
          {"type":"function","function":{"name":"list_devices","description":"List all network devices","parameters":{"type":"object","properties":{}}}},
          {"type":"function","function":{"name":"show_version","description":"Show version info","parameters":{"type":"object","properties":{"device_name":{"type":"string"}},"required":["device_name"]}}},
          {"type":"function","function":{"name":"show_interfaces","description":"Show interfaces","parameters":{"type":"object","properties":{"device_name":{"type":"string"}},"required":["device_name"]}}},
          {"type":"function","function":{"name":"run_command","description":"Run safe command","parameters":{"type":"object","properties":{"device_name":{"type":"string"},"command":{"type":"string"}},"required":["device_name","command"]}}},
        ]
    def dispatch(self,fn,args):
        if fn=="list_devices":return _list_devices()
        if fn=="show_version":return _show_version(args["device_name"])
        if fn=="show_interfaces":return _show_interfaces(args["device_name"])
        if fn=="run_command":return _run_command(args["device_name"],args["command"])
        return f"unknown tool {fn}"
    def process(self,msg):
        self.hist.append({"role":"user","content":msg})
        sys="You are a helpful network assistant. Use read-only commands only."
        while True:
            r=self.client.chat.completions.create(model="gpt-3.5-turbo",
                messages=[{"role":"system","content":sys},*self.hist],
                tools=self.tools(),tool_choice="auto")
            m=r.choices[0].message
            if not getattr(m,"tool_calls",None):
                self.hist.append({"role":"assistant","content":m.content})
                return m.content
            for tc in m.tool_calls:
                fn, a = tc.function.name, json.loads(tc.function.arguments or "{}")
                print(f"→ {fn} {a}")
                res=self.dispatch(fn,a)
                self.hist.append({"role":"assistant","content":None,"tool_calls":[{"id":tc.id,"type":"function","function":{"name":fn,"arguments":json.dumps(a)}}]})
                self.hist.append({"tool_call_id":tc.id,"role":"tool","name":fn,"content":str(res)})

    def chat(self):
        print("AI+MCP Network Agent ready. Type 'quit' to exit.")
        while True:
            q=input("You: ")
            if q.lower() in ("quit","exit"):break
            ans=self.process(q)
            print(f"Agent: {ans}\n")

if __name__=="__main__":
    AINetworkAgent().chat()
