-- hyprtack settings for Hyprland's Lua config. install.sh copies this file to
-- ~/.config/hypr/hyprtack.lua and loads it from hyprland.lua.

-- Change the keys here.
local key_full  = "SUPER + SHIFT + S"   -- select, then pin / save / copy
local key_quick = "Print"               -- select; copy and save on release

-- If Hyprland's PATH lacks ~/.local/bin, write the full path here.
local hyprtack = "hyprtack"

hl.bind(key_full, hl.dsp.exec_cmd(hyprtack .. " full"))
hl.bind(key_quick, hl.dsp.exec_cmd(hyprtack .. " quick"))

-- Start the resident process at login.
hl.on("hyprland.start", function()
    hl.exec_cmd(hyprtack)
end)

-- The frozen overlay must appear instantly.
hl.layer_rule({
    match = { namespace = "^hyprtack-" },
    name = "hyprtackNoAnim",
    no_anim = true
})

-- Pins are ordinary windows. Match them by class only: the title is not set
-- yet when Hyprland applies its rules.
hl.window_rule({
    match = { class = "^io\\.github\\._7yrv0id\\.hyprtack$" },
    name = "hyprtackPin",
    float = true,
    pin = true,
    no_anim = true,
    border_size = 0,
    rounding = 0,
    no_shadow = true,
    no_blur = true,
    keep_aspect_ratio = true,
    no_initial_focus = true,
    no_follow_mouse = true
})
