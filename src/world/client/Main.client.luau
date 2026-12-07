-- Lanternroot Hollow: presentation only. Server attributes remain authoritative.
-- Folder mapping: StarterPlayer.StarterPlayerScripts.LanternrootClient.
-- No remotes, purchases, character changes, control overrides, or external assets.
local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local player = Players.LocalPlayer
if not player then
	warn("Lanternroot HUD: local player unavailable")
	return
end

local connections = {}
local stateConnections = {}
local alive = true
local gui
local playerGui
local state
local toastRevision = 0

local function listen(signal, callback, bucket)
	local connection = signal:Connect(callback)
	table.insert(bucket or connections, connection)
	return connection
end

local function disconnectAll(bucket)
	for _, connection in ipairs(bucket) do
		connection:Disconnect()
	end
	table.clear(bucket)
end

local palette = {
	forest = Color3.fromRGB(13, 29, 29),
	deep = Color3.fromRGB(8, 20, 23),
	teal = Color3.fromRGB(106, 224, 197),
	amber = Color3.fromRGB(255, 205, 121),
	text = Color3.fromRGB(237, 247, 231),
	muted = Color3.fromRGB(181, 204, 195),
	line = Color3.fromRGB(57, 93, 83),
}

local function make(className, properties, parent)
	local instance = Instance.new(className)
	for key, value in pairs(properties) do
		instance[key] = value
	end
	instance.Parent = parent
	return instance
end

local function round(instance, radius)
	make("UICorner", { CornerRadius = UDim.new(0, radius or 12) }, instance)
end

local function panel(name, parent)
	local frame = make("Frame", {
		Name = name,
		BackgroundColor3 = palette.forest,
		BackgroundTransparency = 0.04,
		BorderSizePixel = 0,
	}, parent)
	round(frame)
	make("UIStroke", { Color = palette.line, Thickness = 1, Transparency = 0.15 }, frame)
	return frame
end

local function text(name, content, size, color, parent)
	return make("TextLabel", {
		Name = name,
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Text = content,
		TextColor3 = color or palette.text,
		TextSize = size,
		Font = Enum.Font.GothamMedium,
		TextXAlignment = Enum.TextXAlignment.Left,
		TextYAlignment = Enum.TextYAlignment.Center,
		TextWrapped = true,
		RichText = false,
	}, parent)
end

local function button(name, content, parent)
	local result = make("TextButton", {
		Name = name,
		Text = content,
		Font = Enum.Font.GothamBold,
		TextSize = 15,
		TextColor3 = palette.deep,
		BackgroundColor3 = palette.teal,
		BorderSizePixel = 0,
		AutoButtonColor = true,
		Selectable = true,
		Active = true,
	}, parent)
	round(result, 10)
	return result
end

local function numeric(instance, key)
	local value = instance and instance:GetAttribute(key)
	if type(value) ~= "number" or value ~= value or value == math.huge or value == -math.huge then
		return 0
	end
	return math.max(0, math.floor(value))
end

local function stringAttribute(instance, key, fallback)
	local value = instance and instance:GetAttribute(key)
	if type(value) == "string" and value:match("%S") then
		return value
	end
	return fallback
end

local function startHud(container)
	if gui or not alive then
		return
	end
	playerGui = container
	-- Prevent duplicate HUDs if Studio restarts this LocalScript.
	local previous = container:FindFirstChild("LanternrootHUD")
	if previous then
		previous:Destroy()
	end
	gui = make("ScreenGui", {
		Name = "LanternrootHUD",
		ResetOnSpawn = false,
		IgnoreGuiInset = false,
		ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets,
		ClipToDeviceSafeArea = true,
		ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
		DisplayOrder = 10,
	}, container)

	local root = make("Frame", {
		Name = "SafeCanvas",
		BackgroundTransparency = 1,
		Size = UDim2.fromScale(1, 1),
	}, gui)
	local header = panel("FieldJournal", root)
	local title = text("Title", "LANTERNROOT HOLLOW", 19, palette.text, header)
	title.Font = Enum.Font.GothamBold
	local phase = text("Phase", "CONNECTING TO THE HOLLOW…", 14, palette.amber, header)
	local helpButton = button("Help", "HELP", header)
	local toggleButton = button("ToggleJournal", "-", header)
	local stats = make("Frame", { Name = "Supplies", BackgroundTransparency = 1 }, header)
	local statLabels = {}
	for index, key in ipairs({ "Seeds", "Glow", "Harvests", "Nights" }) do
		local cell = make("Frame", {
			Name = key,
			BackgroundColor3 = palette.deep,
			BorderSizePixel = 0,
			Position = UDim2.new((index - 1) / 4, 0, 0, 0),
			Size = UDim2.new(0.25, -5, 1, 0),
		}, stats)
		round(cell, 8)
		local value = text("Value", "0", 20, key == "Glow" and palette.amber or palette.teal, cell)
		value.Font = Enum.Font.GothamBold
		value.Position = UDim2.fromOffset(9, 2)
		value.Size = UDim2.new(1, -18, 0, 25)
		local caption = text("Caption", string.upper(key), 11, palette.muted, cell)
		caption.Position = UDim2.fromOffset(9, 27)
		caption.Size = UDim2.new(1, -18, 0, 17)
		statLabels[key] = value
	end
	local objective = text("Objective", "Find the camp and follow the proximity prompts.", 14, palette.text, header)
	objective.TextYAlignment = Enum.TextYAlignment.Top
	objective.TextTruncate = Enum.TextTruncate.AtEnd
	local fragment = text("Fragment", "BEACON FRAGMENT  •  Not recovered", 12, palette.muted, header)
	local footer = text("SessionNotice", "Session-only progress • No purchases", 11, palette.muted, root)
	footer.TextXAlignment = Enum.TextXAlignment.Right

	local toast = panel("MessageToast", root)
	toast.Visible = false
	toast.ZIndex = 5
	local toastText = text("Message", "", 15, palette.text, toast)
	toastText.Size = UDim2.new(1, -28, 1, -16)
	toastText.Position = UDim2.fromOffset(14, 8)
	toastText.ZIndex = 6

	-- A bounded, scrollable card remains usable on small landscape phones.
	-- The close action sits outside the scroller and always has a 44px target.
	local shade = make("Frame", {
		Name = "JournalOverlay",
		Size = UDim2.fromScale(1, 1),
		BackgroundColor3 = palette.deep,
		BackgroundTransparency = 0.18,
		BorderSizePixel = 0,
		Visible = false,
		ZIndex = 20,
	}, root)
	local card = panel("JournalCard", shade)
	card.ZIndex = 21
	local cardTitle = text("Heading", "A LIGHT IN THE ROOTS", 21, palette.amber, card)
	cardTitle.Font = Enum.Font.GothamBold
	cardTitle.Position = UDim2.fromOffset(18, 12)
	cardTitle.Size = UDim2.new(1, -36, 0, 52)
	cardTitle.ZIndex = 22
	local scroll = make("ScrollingFrame", {
		Name = "Instructions",
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Position = UDim2.fromOffset(18, 68),
		Size = UDim2.new(1, -36, 1, -138),
		CanvasSize = UDim2.fromOffset(0, 0),
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 5,
		ScrollBarImageColor3 = palette.teal,
		Selectable = true,
		ZIndex = 22,
	}, card)
	local body = text("Body", "", 16, palette.text, scroll)
	body.Size = UDim2.new(1, -12, 0, 0)
	body.AutomaticSize = Enum.AutomaticSize.Y
	body.TextYAlignment = Enum.TextYAlignment.Top
	body.ZIndex = 23
	local close = button("Continue", "EXPLORE THE HOLLOW", card)
	close.Position = UDim2.new(0, 18, 1, -60)
	close.Size = UDim2.new(1, -36, 0, 44)
	close.ZIndex = 22

	local helpCopy = "1  GROW YOUR LIGHT\nApproach a garden plot. Use its proximity prompt to plant Seeds, then return to harvest when ready.\n\n2  PREPARE FOR NIGHT\nKeep your Glow for the beacon. The camp lantern marks a permanent safe zone; return inside its glowing boundary when the night creature appears.\n\n3  FOLLOW THE ROOTS\nTravel the root path and its checkpoints to recover the beacon fragment.\n\n4  BRING BACK THE DAWN\nSurvive the night, then restore the beacon. Follow your objective for the next step.\n\nCONTROLS\nKeep the normal Roblox move, jump and camera controls. Walk close to an object, then use the on-screen proximity prompt: tap on touch, or use the key / controller button it displays. Some prompts require a hold.\n\nProgress lasts only for this server session. Leaving or using the camp reset prompt starts fresh. No purchases or paid advantages."
	local victoryCopy = "The beacon shines again. You brought light back to Lanternroot Hollow!\n\nYou can keep exploring with normal Roblox controls. To start a fresh run, approach camp and use the reset proximity prompt there. Closing this card does not reset your progress.\n\nThis is session-only progress: it is not saved after leaving. There are no purchases."
	local overlayMode
	local priorSelection
	local victoryShown = false
	local showMessage
	close.NextSelectionUp = scroll
	scroll.NextSelectionDown = close

	local function showOverlay(mode)
		if not shade.Visible then
			priorSelection = GuiService.SelectedObject
		end
		overlayMode = mode
		shade.Visible = true
		helpButton.Selectable = false
		toggleButton.Selectable = false
		toast.Visible = false
		cardTitle.Text = mode == "victory" and "THE HOLLOW SHINES AGAIN" or "A LIGHT IN THE ROOTS"
		body.Text = mode == "victory" and victoryCopy or helpCopy
		close.Text = mode == "victory" and "KEEP EXPLORING" or "EXPLORE THE HOLLOW"
		scroll.CanvasPosition = Vector2.new(0, 0)
		if UserInputService.GamepadEnabled then
			GuiService.SelectedObject = close
		end
	end

	listen(close.Activated, function()
		shade.Visible = false
		helpButton.Selectable = true
		toggleButton.Selectable = true
		overlayMode = nil
		if showMessage then
			showMessage()
		end
		if priorSelection and priorSelection.Parent and priorSelection:IsDescendantOf(playerGui) then
			GuiService.SelectedObject = priorSelection
		elseif GuiService.SelectedObject and GuiService.SelectedObject:IsDescendantOf(card) then
			GuiService.SelectedObject = helpButton
		end
	end)
	listen(helpButton.Activated, function()
		showOverlay("help")
	end)
	listen(UserInputService.LastInputTypeChanged, function(inputType)
		if shade.Visible and inputType.Name:match("Gamepad") then
			GuiService.SelectedObject = close
		end
	end)

	-- nil follows the device default; explicit choices survive every resize.
	local minimized
	local mobileLayout = false
	local function layout()
		local width = root.AbsoluteSize.X
		local height = root.AbsoluteSize.Y
		local compact = UserInputService.TouchEnabled or width < 600 or height < 500
		mobileLayout = compact
		local collapsed = minimized
		if collapsed == nil then
			collapsed = compact
		end
		local margin = compact and 10 or 20
		local headerWidth = math.max(1, math.min(collapsed and 300 or (compact and 440 or 540), width - margin * 2))
		header.Position = UDim2.fromOffset(margin, margin)
		header.Size = UDim2.fromOffset(headerWidth, collapsed and 52 or (compact and 156 or 224))
		title.Visible = not collapsed and not compact
		stats.Visible = not collapsed
		objective.Visible = not collapsed
		fragment.Visible = not collapsed and not compact
		toggleButton.Text = collapsed and "+" or "-"
		toggleButton.Position = UDim2.new(1, -48, 0, 4)
		toggleButton.Size = UDim2.fromOffset(44, 44)
		title.TextSize = 19
		title.Position = UDim2.fromOffset(14, 10)
		title.Size = UDim2.new(1, -126, 0, 38)
		helpButton.Position = UDim2.new(1, -104, 0, 4)
		helpButton.Size = UDim2.fromOffset(52, 44)
		phase.Position = UDim2.fromOffset(collapsed and 8 or 14, (collapsed or compact) and 4 or 49)
		phase.Size = UDim2.new(1, (collapsed or compact) and -120 or -28, 0, (collapsed or compact) and 44 or 24)
		phase.TextSize = collapsed and 12 or 14
		stats.Position = UDim2.fromOffset(14, compact and 52 or 80)
		stats.Size = UDim2.new(1, -23, 0, 48)
		objective.Position = UDim2.fromOffset(14, compact and 106 or 138)
		objective.Size = UDim2.new(1, -28, 0, compact and 42 or 56)
		fragment.Position = UDim2.new(0, 14, 1, -25)
		fragment.Size = UDim2.new(1, -28, 0, 18)
		footer.Position = UDim2.new(1, -math.min(width - 20, 340) - 10, 1, -25)
		footer.Size = UDim2.fromOffset(math.max(1, math.min(width - 20, 340)), 18)
		-- Toast stays near the top, clear of the virtual thumbstick / jump area.
		toast.Position = UDim2.fromOffset(margin, margin + header.Size.Y.Offset + 8)
		toast.Size = UDim2.fromOffset(headerWidth, 64)
		local cardWidth = math.max(1, math.min(520, width - margin * 2))
		local cardHeight = math.max(1, math.min(540, height - margin * 2))
		card.AnchorPoint = Vector2.new(0.5, 0.5)
		card.Position = UDim2.fromScale(0.5, 0.5)
		card.Size = UDim2.fromOffset(cardWidth, cardHeight)
	end
	listen(root:GetPropertyChangedSignal("AbsoluteSize"), layout)
	layout()
	listen(toggleButton.Activated, function()
		if shade.Visible then
			return
		end
		if minimized == nil then
			minimized = not mobileLayout
		else
			minimized = not minimized
		end
		layout()
	end)

	local function updatePlayer()
		statLabels.Seeds.Text = tostring(numeric(player, "Seeds"))
		statLabels.Glow.Text = tostring(numeric(player, "Glow"))
		statLabels.Harvests.Text = tostring(numeric(player, "Harvests"))
		statLabels.Nights.Text = tostring(numeric(player, "NightsSurvived"))
		local won = player:GetAttribute("Won") == true
		local hasFragment = player:GetAttribute("HasFragment") == true
		objective.Text = "NEXT  /  " .. stringAttribute(player, "Objective", "Plant and harvest via nearby prompts. Bring Glow to camp.")
		fragment.Text = hasFragment and "BEACON FRAGMENT  •  Recovered" or "BEACON FRAGMENT  •  Not recovered"
		fragment.TextColor3 = hasFragment and palette.teal or palette.muted
		if won and not victoryShown then
			victoryShown = true
			showOverlay("victory")
		elseif not won and victoryShown then
			victoryShown = false
			if overlayMode == "victory" then
				shade.Visible = false
				helpButton.Selectable = true
				toggleButton.Selectable = true
				overlayMode = nil
				if GuiService.SelectedObject and GuiService.SelectedObject:IsDescendantOf(card) then
					GuiService.SelectedObject = helpButton
				end
			end
		end
	end

	showMessage = function()
		local message = stringAttribute(player, "Message", "")
		toastRevision = toastRevision + 1
		local revision = toastRevision
		toastText.Text = message
		toast.Visible = message ~= "" and not shade.Visible
		task.delay(7, function()
			if alive and revision == toastRevision then
				toast.Visible = false
			end
		end)
	end

	local function updateState()
		if not state then
			phase.Text = "CONNECTING  •  Waiting for the hollow"
			phase.TextColor3 = palette.muted
			return
		end
		local currentPhase = stringAttribute(state, "Phase", "Waiting")
		local remaining = numeric(state, "Remaining")
		local time = string.format("%d:%02d", math.floor(remaining / 60), remaining % 60)
		local phaseName = currentPhase == "Day" and "DAY" or (currentPhase == "Night" and "NIGHT" or "WAITING")
		phase.Text = string.format("%s  •  %s  •  CYCLE %d", phaseName, time, numeric(state, "Cycle"))
		phase.TextColor3 = currentPhase == "Night" and palette.teal or palette.amber
	end

	local function bindState(candidate)
		if candidate and (candidate.Name ~= "LanternrootState" or not candidate:IsA("Folder")) then
			return
		end
		disconnectAll(stateConnections)
		state = candidate
		if state then
			for _, key in ipairs({ "Phase", "Remaining", "Cycle" }) do
				listen(state:GetAttributeChangedSignal(key), updateState, stateConnections)
			end
		end
		updateState()
	end

	for _, key in ipairs({ "Seeds", "Glow", "Harvests", "NightsSurvived", "HasFragment", "Won", "Objective" }) do
		listen(player:GetAttributeChangedSignal(key), updatePlayer)
	end
	listen(player:GetAttributeChangedSignal("Message"), showMessage)
	listen(ReplicatedStorage.ChildAdded, function(child)
		if child.Name == "LanternrootState" then
			bindState(child)
		end
	end)
	listen(ReplicatedStorage.ChildRemoved, function(child)
		if child == state then
			bindState(nil)
		end
	end)
	-- Subscribe before discovery: late replication and replacement both recover.
	bindState(ReplicatedStorage:FindFirstChild("LanternrootState"))
	-- Mobile help is opt-in so first arrival does not cover gameplay.
	if not mobileLayout then
		showOverlay("help")
	end
	updatePlayer()
	showMessage()

	listen(gui.Destroying, function()
		alive = false
		toastRevision = toastRevision + 1
		if GuiService.SelectedObject and GuiService.SelectedObject:IsDescendantOf(gui) then
			GuiService.SelectedObject = nil
		end
		disconnectAll(stateConnections)
		disconnectAll(connections)
	end)
end

-- Do not block indefinitely on PlayerGui. Keep a late-arrival fallback active.
listen(player.ChildAdded, function(child)
	if child:IsA("PlayerGui") then
		startHud(child)
	end
end)
local container = player:FindFirstChildOfClass("PlayerGui") or player:WaitForChild("PlayerGui", 10)
if container and container:IsA("PlayerGui") then
	startHud(container)
else
	warn("Lanternroot HUD: PlayerGui delayed; waiting via ChildAdded")
end
