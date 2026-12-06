-- Pure rules: server is the only authority that applies these decisions.
local Rules = {}

function Rules.canRestore(progress, config)
	return not progress.Won
		and progress.HasFragment
		and progress.Glow >= config.RequiredGlow
		and progress.Harvests >= config.RequiredHarvests
		and progress.NightsSurvived >= config.RequiredNights
end

function Rules.objective(progress, config)
	if progress.Won then
		return "Beacon restored! Enjoy the hollow or begin a new journey at camp."
	end
	if not progress.HasFragment then
		return "Grow Glowroot; climb the marked roots and claim the beacon fragment."
	end
	if progress.Harvests < config.RequiredHarvests or progress.Glow < config.RequiredGlow then
		return string.format("Harvest Glowroot: %d/%d harvests, %d/%d glow.", progress.Harvests, config.RequiredHarvests, progress.Glow, config.RequiredGlow)
	end
	if progress.NightsSurvived < config.RequiredNights then
		return "Survive a full night. The camp lantern keeps Wisps away."
	end
	return "Return to the camp beacon and restore its light!"
end

function Rules.isSafe(x, z, radius)
	return x * x + z * z <= radius * radius
end

return Rules
