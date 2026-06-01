init python:
    renpy.music.register_channel("loop_sound", mixer="sfx", loop=True)
    config.image_cache_size_mb = 2048
    config.predict_statements = 5
    config.predict_screens = False
    config.fast_skipping = False
    config.skip_sounds = True
    config.rollback_enabled = False
    config.has_autosave = False
    config.has_quicksave = False
    config.keymap["save"] = []
    config.keymap["quick_save"] = []
    config.keymap["quick_load"] = []
    config.keymap["load"] = []
    config.keymap["rollback"] = []
    config.keymap["rollforward"] = []
    config.keymap["fast_skip"] = []

    def esc_pause(seconds):
        if renpy.is_skipping():
            return False
        return renpy.pause(seconds)

    def cleanup_scenario_audio():
        renpy.music.stop(channel="voice")
        renpy.music.stop(channel="sound")
        renpy.music.stop(channel="loop_sound")
        renpy.music.stop(channel="music")

    def exit_current_scenario():
        global current_scenario_exit_label

        target = current_scenario_exit_label
        if not target:
            return

        current_scenario_exit_label = None
        renpy.stop_skipping()
        cleanup_scenario_audio()
        renpy.pop_call()
        renpy.jump(target)

default current_scenario_exit_label = None

image black = Solid("#000")

transform fill_screen:
    xysize (config.screen_width, config.screen_height)
    fit "fill"

transform stand_left:
    xpos -405
    zoom 1.5

transform stand_center:
    xpos 0
    zoom 1.5

transform stand_right:
    xpos 555
    zoom 1.5

label start:
    jump character_loop

label character_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ char_id = renpy.call_screen("character_select")
    if type(char_id) is not int:
        return
    jump scenario_loop

label scenario_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ scenario_idx = renpy.call_screen("scenario_select", char_id=char_id)
    if type(scenario_idx) is not int:
        jump character_loop
    $ scenario_label = "adv_char_{}_{}".format(char_id, scenario_idx)
    if not renpy.has_label(scenario_label):
        jump scenario_loop
    $ renpy.block_rollback(purge=True)
    $ current_scenario_exit_label = "scenario_loop"
    call expression scenario_label from _call_expression
    $ current_scenario_exit_label = None
    $ cleanup_scenario_audio()
    $ renpy.stop_skipping()
    jump scenario_loop

label main_story_chapter_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ chapter_id = renpy.call_screen("main_story_select")
    if type(chapter_id) is not int:
        return
    jump main_story_episode_loop

label main_story_episode_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ episode_id = renpy.call_screen("main_story_episode_select", chapter_id=chapter_id)
    if type(episode_id) is not int:
        jump main_story_chapter_loop
    $ scenario_label = "adv_main_{}_{}".format(chapter_id, episode_id)
    if not renpy.has_label(scenario_label):
        jump main_story_episode_loop
    $ renpy.block_rollback(purge=True)
    $ current_scenario_exit_label = "main_story_episode_loop"
    call expression scenario_label from _call_expression_2
    $ current_scenario_exit_label = None
    $ cleanup_scenario_audio()
    $ renpy.stop_skipping()
    jump main_story_episode_loop

label event_story_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ event_id = renpy.call_screen("event_story_select")
    if type(event_id) is not int:
        return
    jump event_story_episode_loop

label event_story_episode_loop:
    $ renpy.block_rollback(purge=True)
    $ renpy.stop_skipping()
    $ current_scenario_exit_label = None
    $ episode_id = renpy.call_screen("event_story_episode_select", event_id=event_id)
    if type(episode_id) is not int:
        jump event_story_loop
    $ scenario_label = "adv_event_{}_{}".format(event_id, episode_id)
    if not renpy.has_label(scenario_label):
        jump event_story_episode_loop
    $ renpy.block_rollback(purge=True)
    $ current_scenario_exit_label = "event_story_episode_loop"
    call expression scenario_label from _call_expression_3
    $ current_scenario_exit_label = None
    $ cleanup_scenario_audio()
    $ renpy.stop_skipping()
    jump event_story_episode_loop
