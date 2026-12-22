-- hyprtack: add this to ~/.config/hypr/hyprland.lua (Hyprland's Lua config).

-- Start the resident process at login. If Hyprland's PATH lacks ~/.local/bin,
-- write the full path here.
hl.on("hyprland.start", function()
    hl.exec_cmd("hyprtack")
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

hl.bind("SUPER + SHIFT + S", hl.dsp.exec_cmd("gapplication action io.github._7yrv0id.hyprtack capture \"'full'\""))
hl.bind("Print", hl.dsp.exec_cmd("gapplication action io.github._7yrv0id.hyprtack capture \"'quick'\""))
