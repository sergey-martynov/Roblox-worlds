"""Offline Lua-compatible execution against a deliberately small Roblox API mock.
Run: uv run --no-project --with lupa python src/world/server/tests/test_runtime.py
Not a substitute for Roblox Studio physics, replication, visual or device testing.
"""
from pathlib import Path
from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parents[2]
lua = LuaRuntime(unpack_returned_tuples=True)
lua.execute(r'''
local now = 0
os.clock = function() return now end
function advance(seconds) now = now + seconds end
table.freeze = function(t) return t end
local vec = {}
vec.__index = function(t,k)
 if k == "Magnitude" then return math.sqrt(t.X*t.X+t.Y*t.Y+t.Z*t.Z) end
 if k == "Unit" then local m=math.sqrt(t.X*t.X+t.Y*t.Y+t.Z*t.Z); return Vector3.new(t.X/m,t.Y/m,t.Z/m) end
 return vec[k]
end
vec.__add=function(a,b) return Vector3.new(a.X+b.X,a.Y+b.Y,a.Z+b.Z) end
vec.__sub=function(a,b) return Vector3.new(a.X-b.X,a.Y-b.Y,a.Z-b.Z) end
vec.__mul=function(a,b) return Vector3.new(a.X*b,a.Y*b,a.Z*b) end
Vector3={new=function(x,y,z) return setmetatable({X=x,Y=y,Z=z},vec) end}
Vector3.zero=Vector3.new(0,0,0)
local cf={}
cf.__mul=function(a,b) return a end
CFrame={new=function(x,y,z) return setmetatable({Position=type(x)=="table" and x or Vector3.new(x or 0,y or 0,z or 0)},cf) end,Angles=function() return setmetatable({},cf) end}
Color3={fromRGB=function(r,g,b) return {r,g,b} end}
UDim={new=function(...) return {...} end}
UDim2={fromScale=function(...) return {...} end}
Enum=setmetatable({}, {__index=function(t,k) local v=setmetatable({}, {__index=function(_,n)return n end}); rawset(t,k,v); return v end})
Random={new=function() return {NextNumber=function(_,a,b)return (a+b)/2 end} end}
function signal()
 local s={handlers={}}
 function s:Connect(fn) table.insert(self.handlers,fn); return {} end
 function s:Fire(...) for _,fn in ipairs(self.handlers) do fn(...) end end
 return s
end
all={}
local methods={}
function methods:SetAttribute(k,v) self.attributes[k]=v end
function methods:GetAttribute(k) return self.attributes[k] end
function methods:FindFirstChild(name) for _,o in ipairs(all) do if o.Parent==self and o.Name==name and not o.destroyed then return o end end end
function methods:WaitForChild(name) return assert(self:FindFirstChild(name),name) end
function methods:FindFirstChildOfClass(class) for _,o in ipairs(all) do if o.Parent==self and o.ClassName==class then return o end end end
function methods:Destroy() self.destroyed=true; self.Parent=nil end
function methods:TakeDamage(n) self.Health=self.Health-n; if self.Health<=0 then self.Died:Fire() end end
function methods:PivotTo(destination) self:FindFirstChild("HumanoidRootPart").Position=destination.Position end
local mt={__index=function(t,k)
 if k=="CFrame" then return CFrame.new(t.Position or Vector3.zero) end
 return methods[k]
end}
Instance={new=function(class)
 local o=setmetatable({ClassName=class,Name=class,attributes={},Triggered=signal(),Died=signal(),CharacterAdded=signal(),Enabled=true,Health=100},mt)
 table.insert(all,o); return o
end}
workspace=Instance.new("Workspace")
local replicated=Instance.new("ReplicatedStorage")
local shared=Instance.new("Folder"); shared.Name="LanternrootShared"; shared.Parent=replicated
for _,n in ipairs({"Config","Rules"}) do local m=Instance.new("ModuleScript"); m.Name=n; m.Parent=shared end
players={PlayerAdded=signal(),PlayerRemoving=signal(),list={}}
function players:GetPlayers() return self.list end
heartbeat=signal()
local services={Players=players,ReplicatedStorage=replicated,Lighting={},RunService={Heartbeat=heartbeat}}
game={GetService=function(_,n)return assert(services[n],n) end}
task={delay=function() end,spawn=function(fn,...) fn(...) end}
modules={}
require=function(m) return assert(modules[m.Name],m.Name) end
function newPlayer(name)
 local p=Instance.new("Player"); p.Name=name; p.DisplayName=name
 local c=Instance.new("Model"); local h=Instance.new("Humanoid"); h.Parent=c
 local r=Instance.new("Part"); r.Name="HumanoidRootPart"; r.Position=Vector3.new(0,5,0); r.Parent=c
 p.Character=c; table.insert(players.list,p); players.PlayerAdded:Fire(p); return p
end
function named(name)
 for _,o in ipairs(all) do if o.Name==name and not o.destroyed then return o end end
 error("Missing object: "..name)
end
function trigger(player,target,action,remote)
 local t=named(target)
 if not remote then player.Character:FindFirstChild("HumanoidRootPart").Position=t.Position end
 advance(0.5)
 for _,o in ipairs(all) do
  if o.ClassName=="ProximityPrompt" and o.Parent==t and (not action or o.ActionText==action) then o.Triggered:Fire(player); return end
 end
 error("Missing prompt: "..target)
end
function tick(seconds) advance(seconds); heartbeat:Fire(seconds) end
''')
for name in ("Config", "Rules"):
    lua.globals()["modules"][name] = lua.execute((ROOT / "shared" / f"{name}.luau").read_text())
lua.execute((ROOT / "server" / "Main.server.luau").read_text())
lua.execute(r'''
local C,R=modules.Config,modules.Rules
assert(C.DaySeconds==120 and C.NightSeconds==60 and C.InitialSeeds>=3)
assert(R.isSafe(0,0,C.SafeRadius) and not R.isSafe(24,0,C.SafeRadius))
local p=newPlayer("Gardener")
local q=newPlayer("Visitor")
assert(p:GetAttribute("Seeds")==3 and p:GetAttribute("Won")==false)
-- Proximity forgery and spam do not grant anything.
trigger(p,"Glowroot bed 1",nil,true)
assert(p:GetAttribute("Seeds")==3)
trigger(p,"Glowroot bed 1")
assert(p:GetAttribute("Seeds")==2)
trigger(q,"Glowroot bed 1")
assert(q:GetAttribute("Seeds")==3 and q:GetAttribute("Glow")==0)
trigger(p,"Glowroot bed 1")
assert(p:GetAttribute("Harvests")==0)
tick(18)
trigger(p,"Glowroot bed 1")
assert(p:GetAttribute("Seeds")==3 and p:GetAttribute("Glow")==3 and p:GetAttribute("Harvests")==1)
for i=1,3 do trigger(p,"Glowroot bed 1"); tick(18); trigger(p,"Glowroot bed 1") end
assert(p:GetAttribute("Glow")==12 and p:GetAttribute("Harvests")==4)
trigger(p,"Seed cache reliquary")
assert(not p:GetAttribute("HasFragment"))
trigger(p,"Checkpoint 2")
trigger(p,"Seed cache reliquary")
assert(not p:GetAttribute("HasFragment"))
for i=1,3 do trigger(p,"Checkpoint "..i) end
trigger(p,"Seed cache reliquary")
assert(p:GetAttribute("HasFragment") and p:GetAttribute("Seeds")==5)
trigger(p,"Sleeping beacon")
assert(not p:GetAttribute("Won"))
-- Advance until night, safe camp survival; mid-night join cannot claim a full night.
p.Character:FindFirstChild("HumanoidRootPart").Position=Vector3.new(0,5,0)
q.Character:FindFirstChild("HumanoidRootPart").Position=Vector3.new(0,5,0)
tick(120)
assert(named("LanternrootState"):GetAttribute("Phase")=="Night")
local late=newPlayer("LateJoin")
tick(60)
assert(p:GetAttribute("NightsSurvived")==1 and late:GetAttribute("NightsSurvived")==0)
assert(named("LanternrootState"):GetAttribute("Cycle")==2)
trigger(p,"Sleeping beacon")
assert(p:GetAttribute("Won") and p:GetAttribute("Glow")==0)
assert(not q:GetAttribute("Won"))
trigger(p,"New journey stone")
assert(not p:GetAttribute("Won") and p:GetAttribute("Seeds")==3 and not p:GetAttribute("HasFragment"))
-- Unattended plots refund seeds; disconnect releases claims.
trigger(p,"Glowroot bed 2"); tick(91)
assert(p:GetAttribute("Seeds")==3)
trigger(p,"Glowroot bed 2"); players.PlayerRemoving:Fire(p)
trigger(q,"Glowroot bed 2")
assert(q:GetAttribute("Seeds")==2)
-- Death cancels full-night credit, but inventory survives.
tick(120)
q.Character:FindFirstChildOfClass("Humanoid"):TakeDamage(1000)
tick(60)
assert(q:GetAttribute("NightsSurvived")==1) -- credit from first night only
assert(q:GetAttribute("Seeds")==3) -- unattended seed returned
-- All fixed client contract fields exist with correct value types.
for _,key in ipairs({"Seeds","Glow","Harvests","NightsSurvived"}) do assert(type(late:GetAttribute(key))=="number") end
for _,key in ipairs({"HasFragment","Won"}) do assert(type(late:GetAttribute(key))=="boolean") end
assert(type(late:GetAttribute("Objective"))=="string")
-- Rejoin is intentionally a fresh session, and dead players cannot interact.
local rejoined=newPlayer("Gardener")
assert(rejoined:GetAttribute("Seeds")==3 and not rejoined:GetAttribute("HasFragment") and not rejoined:GetAttribute("Won"))
local deadSeeds=q:GetAttribute("Seeds")
trigger(q,"Glowroot bed 3")
assert(q:GetAttribute("Seeds")==deadSeeds)
-- Immediate replay of a valid Triggered signal is rate limited.
trigger(late,"Glowroot bed 3")
local firstSeeds=late:GetAttribute("Seeds")
for _,o in ipairs(all) do if o.ClassName=="ProximityPrompt" and o.Parent==named("Glowroot bed 3") then o.Triggered:Fire(late) end end
assert(late:GetAttribute("Seeds")==firstSeeds and late:GetAttribute("Harvests")==0)
-- Real heartbeat Wisp movement/damage; damage cooldown and sanctuary immunity.
tick(120)
assert(named("LanternrootState"):GetAttribute("Phase")=="Night")
local lateRoot=late.Character:FindFirstChild("HumanoidRootPart")
local lateHumanoid=late.Character:FindFirstChildOfClass("Humanoid")
lateRoot.Position=named("Driftwisp").Position
tick(0.1)
assert(lateHumanoid.Health==80)
tick(0.1)
assert(lateHumanoid.Health==80)
lateRoot.Position=Vector3.new(0,3,0)
for i=1,40 do tick(0.1) end
assert(lateHumanoid.Health==80)
assert(not R.isSafe(named("Driftwisp").Position.X,named("Driftwisp").Position.Z,C.SafeRadius))
local progress={Won=false,HasFragment=true,Glow=12,Harvests=4,NightsSurvived=1}
assert(R.canRestore(progress,C))
for _,field in ipairs({"Glow","Harvests","NightsSurvived"}) do
 local original=progress[field]; progress[field]=original-1; assert(not R.canRestore(progress,C)); progress[field]=original
end
progress.HasFragment=false; assert(not R.canRestore(progress,C)); progress.HasFragment=true
progress.Won=true; assert(not R.canRestore(progress,C))
print("PASS: real server boot + pure rules + proximity + rate limiting + ownership + growth + economy + checkpoints + fragment + full-night eligibility + win/replay + expiry + disconnect/rejoin + death + Wisp damage/cooldown/sanctuary + client contract")
''')
print("NOTE: mocked Roblox API only; Studio playtesting remains required.")
