-- Lanternroot Hollow. Server-owned geometry, prompts, economy and session progression.
-- No remotes, external assets, persistence, monetization, or client-provided rewards.
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local Shared = ReplicatedStorage:WaitForChild("LanternrootShared")
local Config = require(Shared:WaitForChild("Config"))
local Rules = require(Shared:WaitForChild("Rules"))

local state = Instance.new("Folder")
state.Name = "LanternrootState"
state:SetAttribute("Phase", "Day")
state:SetAttribute("Remaining", Config.DaySeconds)
state:SetAttribute("Cycle", 1)
state.Parent = ReplicatedStorage
local world = Instance.new("Folder")
world.Name = "LanternrootHollow"
world.Parent = workspace
local random = Random.new(42017)
local profiles = {}
local plots = {}
local checkpoints = {}
local phase = "Day"
local cycle = 1
local phaseEnds = os.clock() + Config.DaySeconds
local camp = Vector3.new(0, 4, 0)
local home = CFrame.new(0, 6, 13)
local colors = {
	grass = Color3.fromRGB(29, 65, 60),
	bark = Color3.fromRGB(62, 49, 66),
	leaf = Color3.fromRGB(30, 91, 87),
	stone = Color3.fromRGB(72, 91, 108),
	mint = Color3.fromRGB(95, 255, 202),
	gold = Color3.fromRGB(255, 206, 112),
	purple = Color3.fromRGB(164, 119, 255),
}

local function part(name, size, position, color, material, parent)
	local p = Instance.new("Part")
	p.Name = name
	p.Anchored = true
	p.Size = size
	p.Position = position
	p.Color = color
	p.Material = material or Enum.Material.SmoothPlastic
	p.TopSurface = Enum.SurfaceType.Smooth
	p.BottomSurface = Enum.SurfaceType.Smooth
	p.Parent = parent or world
	return p
end

local function ball(name, size, position, color, parent)
	local p = part(name, size, position, color, Enum.Material.Neon, parent)
	p.Shape = Enum.PartType.Ball
	p.CanCollide = false
	p.CanTouch = false
	return p
end

local function light(parent, color, range, brightness)
	local l = Instance.new("PointLight")
	l.Color, l.Range, l.Brightness = color, range, brightness
	l.Shadows = false
	l.Parent = parent
	return l
end

local function sign(name, position, text, width, height, face)
	local board = part(name, Vector3.new(width or 16, height or 8, 0.7), position, colors.bark, Enum.Material.Wood)
	local gui = Instance.new("SurfaceGui")
	gui.Face = face or Enum.NormalId.Back
	gui.SizingMode = Enum.SurfaceGuiSizingMode.PixelsPerStud
	gui.PixelsPerStud = 36
	gui.Parent = board
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundColor3 = Color3.fromRGB(17, 35, 40)
	label.BackgroundTransparency = 0.12
	label.TextColor3 = colors.mint
	label.Font = Enum.Font.GothamBold
	label.TextScaled = true
	label.TextWrapped = true
	label.Text = text
	label.Parent = gui
	local pad = Instance.new("UIPadding")
	pad.PaddingTop, pad.PaddingBottom = UDim.new(0.06, 0), UDim.new(0.06, 0)
	pad.PaddingLeft, pad.PaddingRight = UDim.new(0.04, 0), UDim.new(0.04, 0)
	pad.Parent = label
	return label
end

local function living(player)
	local character = player.Character
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	local root = character and character:FindFirstChild("HumanoidRootPart")
	if humanoid and root and humanoid.Health > 0 then
		return root, humanoid
	end
	return nil, nil
end

local function sync(player)
	local profile = profiles[player]
	if not profile then return end
	for _, key in ipairs({ "Seeds", "Glow", "Harvests", "HasFragment", "Won", "NightsSurvived" }) do
		player:SetAttribute(key, profile[key])
	end
	player:SetAttribute("Objective", Rules.objective(profile, Config))
end

local function message(player, text)
	local profile = profiles[player]
	if not profile then return end
	profile.messageVersion = profile.messageVersion + 1
	local version = profile.messageVersion
	player:SetAttribute("Message", text)
	task.delay(7, function()
		if profiles[player] == profile and profile.messageVersion == version then
			player:SetAttribute("Message", "")
		end
	end)
end

-- Triggered is not trusted: independently require living player, distance and rate limit.
local function prompt(target, action, objectText, callback, hold, distance)
	local activationDistance = distance or Config.PromptDistance
	local p = Instance.new("ProximityPrompt")
	p.ActionText, p.ObjectText = action, objectText
	p.HoldDuration = hold or 0.25
	p.MaxActivationDistance = activationDistance
	p.RequiresLineOfSight = false
	p.KeyboardKeyCode = Enum.KeyCode.E
	p.GamepadKeyCode = Enum.KeyCode.ButtonX
	p.Parent = target
	p.Triggered:Connect(function(player)
		local profile = profiles[player]
		local root = living(player)
		if not profile or not root or not p.Enabled then return end
		if (root.Position - target.Position).Magnitude > activationDistance + 0.5 then return end
		local now = os.clock()
		if now - profile.lastAction < Config.ActionCooldown then return end
		profile.lastAction = now
		callback(player, profile)
	end)
	return p
end

-- Compact island with a forgiving solid floor beneath the elevated route.
part("Forest floor", Vector3.new(192, 6, 192), Vector3.new(0, -3, 0), colors.grass, Enum.Material.Grass)
part("Camp dais", Vector3.new(34, 0.6, 34), Vector3.new(0, 0.3, 0), colors.stone, Enum.Material.Slate).Shape = Enum.PartType.Cylinder
-- Cylinder is rotated so its circular face is horizontal.
local dais = world:FindFirstChild("Camp dais")
dais.Size = Vector3.new(0.6, 34, 34)
dais.CFrame = CFrame.new(0, 0.3, 0) * CFrame.Angles(0, 0, math.pi / 2)
local spawn = Instance.new("SpawnLocation")
spawn.Name = "Safe camp spawn"
spawn.Size = Vector3.new(9, 0.4, 9)
spawn.Position = Vector3.new(0, 0.8, 13)
spawn.Anchored, spawn.Neutral = true, true
spawn.Duration = 4
spawn.Material, spawn.Color = Enum.Material.Slate, colors.stone
spawn.Parent = world

for i = 1, 64 do
	local angle = i * math.pi * 2 / 64
	local radius = random:NextNumber(79, 90)
	local x, z = math.cos(angle) * radius, math.sin(angle) * radius
	local height = random:NextNumber(17, 30)
	local trunk = part("Twilight trunk", Vector3.new(4, height, 4), Vector3.new(x, height / 2, z), colors.bark, Enum.Material.Wood)
	trunk.CFrame = trunk.CFrame * CFrame.Angles(0, angle, 0.08)
	local canopy = ball("Velvet canopy", Vector3.new(19, 12, 19), Vector3.new(x, height, z), colors.leaf)
	canopy.Material = Enum.Material.Grass
	for j = 1, 2 do
		local fruit = ball("Lantern fruit", Vector3.new(0.9, 1.8, 0.9), Vector3.new(x + j * 2 - 3, height - 6, z - 2), colors.mint)
		if i % 8 == 0 and j == 1 then light(fruit, colors.mint, 15, 0.7) end
	end
	local rock = part("Boundary crag", Vector3.new(9, 12, 9), Vector3.new(math.cos(angle) * 95, 3, math.sin(angle) * 95), colors.stone, Enum.Material.Slate)
	rock.CFrame = rock.CFrame * CFrame.Angles(0.1, angle, 0.2)
end
for i = 1, 85 do
	local x, z = random:NextNumber(-78, 78), random:NextNumber(-78, 78)
	-- Keep camp, garden and root route unobstructed.
	if math.abs(x) > 32 and z > -20 then
		local h = random:NextNumber(0.6, 2)
		part("Mooncap stem", Vector3.new(0.3, h, 0.3), Vector3.new(x, h / 2, z), colors.bark, Enum.Material.Wood)
		ball("Mooncap", Vector3.new(h * 1.6, 0.5, h * 1.6), Vector3.new(x, h, z), i % 2 == 0 and colors.mint or colors.purple)
	end
end
for i = 1, 36 do
	local a = i * math.pi * 2 / 36
	local marker = ball("Lantern sanctuary boundary", Vector3.new(0.5, 0.25, 0.5), Vector3.new(math.cos(a) * Config.SafeRadius, 0.3, math.sin(a) * Config.SafeRadius), colors.gold)
	marker.Transparency = 0.15
end

part("Lantern plinth", Vector3.new(6, 2, 6), Vector3.new(0, 1, 0), colors.stone, Enum.Material.Slate)
part("Lantern stem", Vector3.new(1, 6, 1), Vector3.new(0, 4, 0), colors.bark, Enum.Material.Wood)
local lantern = ball("Camp heart", Vector3.new(3, 4, 3), Vector3.new(0, 7, 0), colors.gold)
light(lantern, colors.gold, Config.SafeRadius * 2, 2)
for _, x in ipairs({ -2, 2 }) do
	part("Lantern frame", Vector3.new(0.4, 5, 0.4), Vector3.new(x, 7, 0), colors.bark, Enum.Material.Wood)
end
part("Lantern crown", Vector3.new(6, 0.5, 4), Vector3.new(0, 9.6, 0), colors.bark, Enum.Material.Wood)
local beacon = ball("Sleeping beacon", Vector3.new(3, 3, 3), Vector3.new(9, 3, 0), colors.purple)
local beaconLight = light(beacon, colors.purple, 13, 0.5)
part("Beacon base", Vector3.new(5, 1, 5), Vector3.new(9, 0.5, 0), colors.stone, Enum.Material.Slate)

sign("Welcome", Vector3.new(0, 7, -13), "LANTERNROOT HOLLOW\n1  Plant & harvest Glowroot in the six garden beds.\n2  Follow mint roots: 3 checkpoints → fragment.\n3  Survive one FULL night; camp's gold ring is safe.\n4  Restore beacon: fragment + 12 glow + 4 harvests.\nE / X / touch prompts • Session-only; leaving resets progress.", 23, 10)
local clockLabel = sign("Hollow clock", Vector3.new(-12, 4, -4), "DAY", 8, 5)
sign("Root trail guide", Vector3.new(-26, 4, -21), "ROOT TRAIL →\nUse each checkpoint IN ORDER.\nFalls? Recall at a mint stone.\nDeath keeps your checkpoint and harvests.", 13, 6)

local function clearPlot(plot)
	if plot.crop then plot.crop:Destroy() end
	plot.crop, plot.owner, plot.plantedAt = nil, nil, nil
	plot.prompt.ActionText = "Plant Glowroot"
	plot.prompt.ObjectText = "Shared garden • unclaimed"
	plot.soil.Color = Color3.fromRGB(69, 49, 68)
end

local function releasePlots(player, refund)
	for _, plot in ipairs(plots) do
		if plot.owner == player then
			if refund and profiles[player] then profiles[player].Seeds = profiles[player].Seeds + 1 end
			clearPlot(plot)
		end
	end
end

for i = 1, Config.PlotCount do
	local x = (i % 2 == 0) and 23 or 13
	local z = 14 + math.floor((i - 1) / 2) * 9
	part("Garden rim", Vector3.new(8, 0.8, 7), Vector3.new(x, 0.4, z), colors.bark, Enum.Material.Wood)
	local soil = part("Glowroot bed " .. i, Vector3.new(6.8, 0.5, 5.8), Vector3.new(x, 0.9, z), Color3.fromRGB(69, 49, 68), Enum.Material.Ground)
	local plot = { soil = soil }
	plot.prompt = prompt(soil, "Plant Glowroot", "Shared garden • unclaimed", function(player, profile)
		if profile.Won then message(player, "Journey complete! Start a new journey at camp to grow again."); return end
		if plot.owner and plot.owner ~= player then message(player, "This crop belongs to another gardener. Try a free bed; beds are released automatically."); return end
		if not plot.owner then
			if profile.Seeds < 1 then message(player, "Harvest your growing roots, or collect spare seeds from the camp seed basket."); return end
			profile.Seeds = profile.Seeds - 1
			plot.owner, plot.plantedAt = player, os.clock()
			plot.crop = ball("Growing Glowroot", Vector3.new(1, 1, 1), soil.Position + Vector3.new(0, 1.2, 0), colors.mint)
			plot.prompt.ObjectText = player.DisplayName .. "'s Glowroot"
			plot.prompt.ActionText = "Growing..."
			message(player, "Glowroot planted! Ready in " .. Config.GrowSeconds .. " seconds. Harvest returns its seed.")
		elseif os.clock() - plot.plantedAt >= Config.GrowSeconds then
			profile.Seeds = profile.Seeds + 1
			profile.Glow = profile.Glow + Config.HarvestGlow
			profile.Harvests = profile.Harvests + 1
			clearPlot(plot)
			message(player, "+" .. Config.HarvestGlow .. " glow • +1 seed. Your light fuels the beacon.")
		else
			message(player, "Still growing: " .. math.ceil(Config.GrowSeconds - (os.clock() - plot.plantedAt)) .. " seconds.")
		end
		sync(player)
	end)
	table.insert(plots, plot)
end
sign("Garden guide", Vector3.new(23, 4, 40), "GLOWROOT GARDEN\nPlant → wait 18s → harvest\n+3 glow and your seed back\nCrops personal • beds shared\nUncollected crops return seeds after 90s", 16, 7, Enum.NormalId.Front)
local basket = part("Emergency seed basket", Vector3.new(3, 2, 3), Vector3.new(-8, 1, 10), colors.bark, Enum.Material.Wood)
prompt(basket, "Take spare seeds", "Seed basket • prevents getting stuck", function(player, profile)
	-- This is a bounded seed floor, never glow or an objective reward.
	local planted = 0
	for _, plot in ipairs(plots) do if plot.owner == player then planted = planted + 1 end end
	if profile.Seeds + planted < Config.InitialSeeds then
		profile.Seeds = Config.InitialSeeds - planted
		sync(player)
		message(player, "Spare seeds replenished. Plant Glowroot in a free bed.")
	else message(player, "You already have enough seeds, including roots in the soil.") end
end)

-- A fully static, jumpable route avoids moving-platform replication traps.
-- Each rise is <= 3 studs; horizontal gaps <= 3 studs, compatible with default jumping.
local route = {
	Vector3.new(-28, 1, -31), Vector3.new(-35, 4, -31), Vector3.new(-42, 7, -31),
	Vector3.new(-49, 10, -31), Vector3.new(-49, 13, -38), Vector3.new(-42, 16, -38),
	Vector3.new(-35, 19, -38), Vector3.new(-28, 22, -38), Vector3.new(-21, 25, -38),
	Vector3.new(-14, 28, -38), Vector3.new(-7, 31, -38), Vector3.new(0, 34, -38),
}
for i, pos in ipairs(route) do
	local platform = part("Ancient root step " .. i, Vector3.new(5.5, 1.2, 6), pos, i % 3 == 0 and colors.stone or colors.bark, i % 3 == 0 and Enum.Material.Slate or Enum.Material.Wood)
	part("Trail inlay", Vector3.new(3.5, 0.1, 0.3), pos + Vector3.new(0, 0.66, -2), colors.mint, Enum.Material.Neon)
	if i % 3 == 0 and i <= 9 then
		local index = math.floor(i / 3)
		checkpoints[index] = CFrame.new(pos + Vector3.new(0, 4, 0))
		local marker = ball("Checkpoint " .. index, Vector3.new(1.5, 2, 1.5), pos + Vector3.new(0, 2, -2), colors.mint)
		light(marker, colors.mint, 10, 0.7)
		prompt(marker, "Attune checkpoint " .. index, "Root trail checkpoint", function(player, profile)
			if profile.checkpoint < index - 1 then message(player, "Attune the earlier checkpoint first."); return end
			if profile.checkpoint < index then profile.checkpoint = index end
			message(player, "Checkpoint " .. index .. " saved. Recall stones and respawn return you here.")
		end, 0.25, 4)
	end
	if i % 3 == 0 then
		part("Ruined root pillar", Vector3.new(2.5, pos.Y, 2.5), Vector3.new(pos.X, pos.Y / 2 - 0.5, pos.Z), colors.stone, Enum.Material.Slate)
	end
end
local cache = part("Seed cache reliquary", Vector3.new(4, 2, 3), route[#route] + Vector3.new(0, 1.8, 0), colors.gold, Enum.Material.Neon)
light(cache, colors.gold, 20, 1)
prompt(cache, "Claim beacon fragment", "Ancient seed cache", function(player, profile)
	if profile.checkpoint < Config.CheckpointCount then message(player, "Attune all three checkpoints on the root trail first."); return end
	if profile.HasFragment then message(player, "You already hold the fragment. Return home to restore the beacon."); return end
	profile.HasFragment = true
	profile.Seeds = profile.Seeds + 2
	sync(player)
	message(player, "Beacon fragment recovered! +2 seeds. The camp beacon is waiting.")
end, 0.7)

local function teleport(player, destination)
	local root = living(player)
	if root then
		root.AssemblyLinearVelocity = Vector3.zero
		root.AssemblyAngularVelocity = Vector3.zero
		player.Character:PivotTo(destination)
	end
end
local function rescueStone(position)
	local stone = ball("Recall stone", Vector3.new(2.5, 2.5, 2.5), position, colors.mint)
	prompt(stone, "Return to checkpoint", "Recall stone • no progress lost", function(player, profile)
		teleport(player, checkpoints[profile.checkpoint] or home)
		message(player, "Returned safely. Your garden and progress are intact.")
	end)
end
rescueStone(Vector3.new(-24, 2, -26))
rescueStone(Vector3.new(-46, 2, -43))
rescueStone(Vector3.new(-12, 2, -45))
local returnStone = ball("Homeward stone", Vector3.new(2, 2, 2), route[#route] + Vector3.new(3, 2, 0), colors.mint)
prompt(returnStone, "Return to camp", "Homeward stone", function(player) teleport(player, home) end)
local homeStone = ball("Camp recall stone", Vector3.new(2, 2, 2), Vector3.new(-10, 2, 4), colors.mint)
prompt(homeStone, "Return to checkpoint", "Camp recall stone", function(player, profile) teleport(player, checkpoints[profile.checkpoint] or home) end)

prompt(beacon, "Restore beacon", "Fragment + 12 glow + 4 harvests + 1 full night", function(player, profile)
	if not Rules.canRestore(profile, Config) then message(player, Rules.objective(profile, Config)); return end
	profile.Glow = profile.Glow - Config.RequiredGlow
	profile.Won = true
	releasePlots(player, true)
	sync(player)
	beacon.Color = colors.gold
	beaconLight.Color, beaconLight.Brightness, beaconLight.Range = colors.gold, 3, 40
	message(player, "YOU RESTORED LANTERNROOT! Your journey is complete. Others can finish independently; replay at camp.")
end, 1)
local resetStone = part("New journey stone", Vector3.new(3, 2, 3), Vector3.new(9, 1, 10), colors.stone, Enum.Material.Slate)
prompt(resetStone, "Begin new journey", "Replay • only after your beacon is restored", function(player, profile)
	if not profile.Won then message(player, "Restore your beacon first. Death never erases your progress."); return end
	releasePlots(player, false)
	profile.Seeds, profile.Glow, profile.Harvests = Config.InitialSeeds, 0, 0
	profile.HasFragment, profile.Won, profile.NightsSurvived = false, false, 0
	profile.checkpoint, profile.nightEligible = 0, nil
	sync(player)
	teleport(player, home)
	message(player, "A fresh journey begins. Session-only progress; no purchases, no persistence.")
	local anyWon = false
	for _, other in pairs(profiles) do if other.Won then anyWon = true end end
	if not anyWon then
		beacon.Color = colors.purple
		beaconLight.Color, beaconLight.Brightness, beaconLight.Range = colors.purple, 0.5, 13
	end
end, 1.5)

-- Original Driftwisp: a bounded ground-level lantern-eater, never enters sanctuary.
local wisp = ball("Driftwisp", Vector3.new(4, 4, 4), Vector3.new(55, 3, 20), colors.purple)
local wispLight = light(wisp, colors.purple, 18, 1.5)
local eye = ball("Driftwisp heart", Vector3.new(1.2, 1.2, 1.2), wisp.Position, colors.gold)
local wispPosition = Vector3.new(55, 3, 20)
local patrolAngle = 0
local hitTimes = {}
local function setPhase(newPhase)
	phase = newPhase
	phaseEnds = os.clock() + (phase == "Day" and Config.DaySeconds or Config.NightSeconds)
	state:SetAttribute("Phase", phase)
	state:SetAttribute("Cycle", cycle)
	Lighting.ClockTime = phase == "Day" and 15 or 0
	Lighting.Brightness = phase == "Day" and 2 or 1
	Lighting.Ambient = phase == "Day" and Color3.fromRGB(103, 131, 139) or Color3.fromRGB(57, 65, 102)
	Lighting.OutdoorAmbient = Lighting.Ambient
	Lighting.FogColor = phase == "Day" and Color3.fromRGB(95, 145, 141) or Color3.fromRGB(28, 35, 64)
	Lighting.FogStart, Lighting.FogEnd = 55, phase == "Day" and 230 or 145
	wisp.Transparency, eye.Transparency = phase == "Day" and 1 or 0.15, phase == "Day" and 1 or 0
	wispLight.Enabled = phase == "Night"
	for player, profile in pairs(profiles) do
		if phase == "Night" then
			profile.nightEligible = living(player) ~= nil and not profile.Won
			message(player, "Night falls! Stay inside the gold ring to avoid the Driftwisp. Survive until dawn.")
		else
			if profile.nightEligible and living(player) then
				profile.NightsSurvived = profile.NightsSurvived + 1
				message(player, "Dawn! Full night survived. Your light grows stronger.")
			end
			profile.nightEligible = nil
			sync(player)
		end
	end
end

local function playerAdded(player)
	if profiles[player] then return end
	profiles[player] = {
		Seeds = Config.InitialSeeds, Glow = 0, Harvests = 0, HasFragment = false,
		Won = false, NightsSurvived = 0, checkpoint = 0, messageVersion = 0,
		lastAction = -math.huge, nightEligible = nil,
	}
	player.RespawnLocation = spawn
	sync(player)
	message(player, "Welcome! Plant Glowroot, climb the mint-marked trail, survive a full night, restore the beacon. Session-only progress.")
	local function characterAdded(character)
		local humanoid = character:WaitForChild("Humanoid", 10)
		local root = character:WaitForChild("HumanoidRootPart", 10)
		if not humanoid or not root or player.Character ~= character or not profiles[player] then return end
		humanoid.Died:Connect(function()
			local profile = profiles[player]
			if profile then
				profile.nightEligible = nil
				message(player, "The roots will bring you back. Checkpoints, seeds and harvests are kept; survive the next full night.")
			end
		end)
		teleport(player, checkpoints[profiles[player].checkpoint] or home)
	end
	player.CharacterAdded:Connect(characterAdded)
	if player.Character then task.spawn(characterAdded, player.Character) end
end
Players.PlayerAdded:Connect(playerAdded)
Players.PlayerRemoving:Connect(function(player)
	releasePlots(player, false)
	profiles[player], hitTimes[player] = nil, nil
end)
for _, player in ipairs(Players:GetPlayers()) do playerAdded(player) end
setPhase("Day")

local housekeeping = 0
RunService.Heartbeat:Connect(function(dt)
	local now = os.clock()
	if now >= phaseEnds then
		if phase == "Day" then setPhase("Night") else cycle = cycle + 1; setPhase("Day") end
	end
	if phase == "Night" then
		local target, nearest = nil, Config.WispChaseRadius
		for player, profile in pairs(profiles) do
			local root = living(player)
			if root and not profile.Won and root.Position.Y < 9 and not Rules.isSafe(root.Position.X, root.Position.Z, Config.SafeRadius + 2) then
				local distance = (Vector3.new(root.Position.X, 3, root.Position.Z) - wispPosition).Magnitude
				if distance < nearest then target, nearest = root.Position, distance end
			end
		end
		patrolAngle = patrolAngle + dt * 0.16
		local goal = target and Vector3.new(target.X, 3, target.Z) or Vector3.new(math.cos(patrolAngle) * 51, 3, math.sin(patrolAngle) * 51)
		local delta = goal - wispPosition
		if delta.Magnitude > 0.01 then
			local nextPosition = wispPosition + delta.Unit * math.min(delta.Magnitude, Config.WispSpeed * math.min(dt, 0.1))
			-- Project candidate onto the sanctuary perimeter, never crossing its interior.
			local flat = Vector3.new(nextPosition.X, 0, nextPosition.Z)
			if flat.Magnitude < Config.SafeRadius + 3 then
				flat = flat.Magnitude > 0.01 and flat.Unit * (Config.SafeRadius + 3) or Vector3.new(Config.SafeRadius + 3, 0, 0)
			end
			if flat.Magnitude > 76 then flat = flat.Unit * 76 end
			wispPosition = Vector3.new(flat.X, 3, flat.Z)
		end
		wisp.Position = wispPosition + Vector3.new(0, math.sin(now * 2) * 0.5, 0)
		eye.Position = wisp.Position + Vector3.new(0, 0, -1.8)
		for player, profile in pairs(profiles) do
			local root, humanoid = living(player)
			if root and not profile.Won and not Rules.isSafe(root.Position.X, root.Position.Z, Config.SafeRadius) and (root.Position - wispPosition).Magnitude <= Config.WispHitRadius then
				if now - (hitTimes[player] or -math.huge) >= Config.WispHitCooldown then
					hitTimes[player] = now
					humanoid:TakeDamage(Config.WispDamage)
					message(player, "The Driftwisp nipped you! Return inside the camp's gold ring.")
				end
			end
		end
	end
	housekeeping = housekeeping + dt
	if housekeeping < 0.5 then return end
	housekeeping = 0
	local remaining = math.max(0, math.ceil(phaseEnds - now))
	state:SetAttribute("Remaining", remaining)
	clockLabel.Text = string.format("%s • %ds\nCycle %d\n%s", string.upper(phase), remaining, cycle, phase == "Night" and "Gold ring = safety" or "Grow • explore • prepare")
	for _, plot in ipairs(plots) do
		if plot.owner then
			local age = now - plot.plantedAt
			if age >= Config.PlotLeaseSeconds then
				local owner = plot.owner
				if profiles[owner] then
					profiles[owner].Seeds = profiles[owner].Seeds + 1
					sync(owner)
					message(owner, "An unattended crop returned its seed; the shared bed is free again.")
				end
				clearPlot(plot)
			elseif age >= Config.GrowSeconds then
				plot.prompt.ActionText = "Harvest Glowroot (+3 glow)"
				plot.crop.Size = Vector3.new(3, 3, 3)
				plot.soil.Color = Color3.fromRGB(58, 101, 85)
			end
		end
	end
	for player, profile in pairs(profiles) do
		local root = living(player)
		if root then
			local position = root.Position
			if position.Y < -12 or math.abs(position.X) > 101 or math.abs(position.Z) > 101 then
				teleport(player, checkpoints[profile.checkpoint] or home)
				message(player, "The hollow recalled you to safety; no progress lost.")
			end
		end
	end
end)
