init python:
    import json
    import os
    import re

    ADV_CHAR_RE = re.compile(r"^adv_char_(\d+)_(\d+)$")
    ADV_MAIN_RE = re.compile(r"^adv_main_(\d+)_(\d+)$")
    ADV_EVENT_RE = re.compile(r"^adv_event_(\d+)_(\d+)$")
    CHARACTER_SELECT_PAGE_SIZE = 18
    MAIN_CHAPTER_SELECT_PAGE_SIZE = 30
    MAIN_CHAPTER_SELECT_COLS = 5
    MAIN_CHAPTER_SELECT_ROWS = 7
    MAIN_CHAPTER_SELECT_TILE_WIDTH = 225
    MAIN_CHAPTER_SELECT_TILE_HEIGHT = 80
    EVENT_SELECT_PAGE_SIZE = 20
    EVENT_SELECT_COLS = 4
    EVENT_SELECT_ROWS = 7
    EVENT_SELECT_TILE_WIDTH = 305
    EVENT_SELECT_TILE_HEIGHT = 100
    CHARACTER_SELECT_COLS = 3
    CHARACTER_SELECT_ROWS = 6
    CHARACTER_SELECT_TILE_WIDTH = 450
    CHARACTER_SELECT_TILE_HEIGHT = 106
    CHARACTER_SELECT_GRID_SPACING = 8
    SCENARIO_EVENT_PREVIEW_INDICES = (4, 5)
    SCENARIO_SELECT_NAV_WIDTH = 180
    SCENARIO_LIST_WIDTH = 430
    SCENARIO_EVENT_PREVIEW_WIDTH = 360
    SCENARIO_EVENT_PREVIEW_HEIGHT = 202
    SKIPPED_EVENT_IMAGE_REFS = {"83438378_8D9589E696CA"}

    scenario_map = {}
    main_story_map = {}
    event_story_map = {}
    event_title_map = {}
    event_icon_map = {}
    char_name_map = {}
    char_image_map = {}
    char_fullbody_map = {}
    char_halfbody_map = {}
    char_episode_icon_map = {}
    scenario_event_image_map = {}

    for lbl in renpy.get_all_labels():
        m = ADV_CHAR_RE.match(lbl)
        if m:
            cid = int(m.group(1))
            idx = int(m.group(2))
            scenario_map.setdefault(cid, []).append(idx)
        m = ADV_MAIN_RE.match(lbl)
        if m:
            chapter_id = int(m.group(1))
            episode_id = int(m.group(2))
            main_story_map.setdefault(chapter_id, []).append(episode_id)
        m = ADV_EVENT_RE.match(lbl)
        if m:
            event_id = int(m.group(1))
            episode_id = int(m.group(2))
            event_story_map.setdefault(event_id, []).append(episode_id)

    for cid in scenario_map:
        scenario_map[cid].sort()

    for chapter_id in main_story_map:
        main_story_map[chapter_id].sort()

    for event_id in event_story_map:
        event_story_map[event_id].sort()

    character_ids = sorted(scenario_map.keys())
    main_chapter_ids = sorted(main_story_map.keys())
    event_ids = sorted(event_story_map.keys())

    def _load_char_names(path):
        with open(path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        result = {}
        for c in meta.get("characters", []):
            names = c.get("inferred_from_scenarios", {}).get("character_names", [])
            result[c["id"]] = " / ".join(names) if names else "Character {}".format(c["id"])
        return result

    def _image_file_exists(image_path):
        return os.path.isfile(os.path.join(renpy.config.gamedir, "images", image_path))

    def _fullbody_image_path(ref):
        return "fullbody/{}.png".format(ref)

    def _event_image_path(ref):
        return "event/{}.png".format(ref)

    def _sprite_image_path(ref):
        return "sprites/{}.png".format(ref)

    def _scenario_json_paths(filename):
        return [
            os.path.normpath(os.path.join(renpy.config.gamedir, os.pardir, os.pardir, "export", "json", "{}.json".format(filename))),
            os.path.normpath(os.path.join(renpy.config.gamedir, "metadata", "json", "{}.json".format(filename))),
        ]

    def _load_scenario_event_images(filename):
        for path in _scenario_json_paths(filename):
            if not os.path.isfile(path):
                continue

            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            images = []
            for ref in data.get("EventImages", []) or []:
                if ref in SKIPPED_EVENT_IMAGE_REFS:
                    continue

                image_path = _event_image_path(ref)
                if _image_file_exists(image_path):
                    images.append(image_path)
            return images

        return []

    def _load_char_fullbodies(path):
        with open(path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        result = {}
        for c in meta.get("characters", []):
            profile_stands = c.get("texture_assets", {}).get("profile_stand", [])
            images = [
                _fullbody_image_path(ref)
                for ref in profile_stands
                if _image_file_exists(_fullbody_image_path(ref))
            ]
            if images:
                result[c["id"]] = images
        return result

    def _load_char_halfbodies(path):
        with open(path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        result = {}
        for c in meta.get("characters", []):
            own_refs = c.get("inferred_from_scenarios", {}).get("own_stand_refs", [])
            if not own_refs:
                continue
            costume_groups = {}
            for ref in own_refs:
                parts = ref.split("_")
                if len(parts) != 4:
                    continue
                costume_id = parts[2]
                image_path = _sprite_image_path(ref)
                if not _image_file_exists(image_path):
                    continue
                costume_groups.setdefault(costume_id, []).append(image_path)
            groups = []
            for costume_id in sorted(costume_groups):
                variants = costume_groups[costume_id]
                groups.append((variants[0], variants))
            if groups:
                result[c["id"]] = groups
        return result

    def _episode_icon_image_path(asset_id):
        return "episode_icons/episode_character_{}.png".format(asset_id)

    def _load_char_episode_icons(path):
        with open(path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        result = {}
        for c in meta.get("characters", []):
            image_path = _episode_icon_image_path(c["asset_id"])
            if _image_file_exists(image_path):
                result[c["id"]] = image_path
        return result

    def _metadata_paths():
        return [
            os.path.normpath(os.path.join(renpy.config.gamedir, os.pardir, os.pardir, "export", "metadata", "characters.json")),
            os.path.normpath(os.path.join(renpy.config.gamedir, "metadata", "characters.json")),
        ]

    for _p in _metadata_paths():
        if not os.path.isfile(_p):
            continue
        try:
            char_name_map = _load_char_names(_p)
            char_fullbody_map = _load_char_fullbodies(_p)
            char_halfbody_map = _load_char_halfbodies(_p)
            char_episode_icon_map = _load_char_episode_icons(_p)
            char_image_map = {}
            for cid in character_ids:
                icon = char_episode_icon_map.get(cid)
                if icon is not None:
                    char_image_map[cid] = icon
                elif cid in char_fullbody_map:
                    char_image_map[cid] = char_fullbody_map[cid][0]
            break
        except (OSError, ValueError, KeyError, TypeError) as exc:
            renpy.log("Unable to load character metadata from {}: {}".format(_p, exc))

    for cid in character_ids:
        for idx in scenario_map.get(cid, []):
            if idx not in SCENARIO_EVENT_PREVIEW_INDICES:
                continue

            filename = "adv_char_{}_{}".format(cid, idx)
            try:
                event_images = _load_scenario_event_images(filename)
                if event_images:
                    scenario_event_image_map.setdefault(cid, {})[idx] = event_images
            except (OSError, ValueError, KeyError, TypeError) as exc:
                renpy.log("Unable to load scenario EventImages from {}: {}".format(filename, exc))

    if not char_name_map:
        char_name_map = {
            cid: "Character {}".format(cid)
            for cid in character_ids
        }

    def _load_event_metadata():
        paths = [
            os.path.normpath(os.path.join(renpy.config.gamedir, os.pardir, os.pardir, "export", "metadata", "events.json")),
            os.path.normpath(os.path.join(renpy.config.gamedir, "metadata", "events.json")),
        ]
        for path in paths:
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                titles = {}
                icons = {}
                for ev in meta.get("events", []):
                    eid = ev.get("id")
                    title_episode = ev.get("title_episode")
                    title = ev.get("title", "")
                    if title and title_episode == 0:
                        titles[eid] = title
                    if ev.get("has_icon", False):
                        icon_id = ev.get("icon_id", "{:03d}".format(eid))
                        icon_path = "episode_icons/episode_event_{}.png".format(icon_id)
                        if _image_file_exists(icon_path):
                            icons[eid] = icon_path
                return titles, icons
            except (OSError, ValueError, KeyError, TypeError) as exc:
                renpy.log("Unable to load event metadata from {}: {}".format(path, exc))
        return {}, {}

    event_title_map, event_icon_map = _load_event_metadata()

    def _translate_char_display_name(name):
        return " / ".join(_(part) for part in name.split(" / "))

    def get_char_name(cid):
        return _translate_char_display_name(char_name_map.get(cid, "Character {}".format(cid)))

    def get_char_image(cid):
        return char_image_map.get(cid)

    def get_char_fullbody_images(cid):
        return char_fullbody_map.get(cid, [])

    def get_char_halfbody_images(cid):
        return char_halfbody_map.get(cid, [])

    def get_scenario_event_images(cid, idx):
        return scenario_event_image_map.get(cid, {}).get(idx, [])

    def get_scenarios(cid):
        return scenario_map.get(cid, [])

    def get_favourite_character_ids():
        if not hasattr(persistent, "favourite_character_ids") or persistent.favourite_character_ids is None:
            persistent.favourite_character_ids = []

        result = []
        seen = set()
        changed = False

        for cid in persistent.favourite_character_ids:
            try:
                cid = int(cid)
            except (TypeError, ValueError):
                changed = True
                continue

            if cid in seen:
                changed = True
                continue

            seen.add(cid)
            result.append(cid)

        if changed or result != persistent.favourite_character_ids:
            persistent.favourite_character_ids = result

        return result

    def is_character_favourite(cid):
        return int(cid) in set(get_favourite_character_ids())

    def toggle_character_favourite(cid):
        cid = int(cid)
        favourites = get_favourite_character_ids()
        if cid in favourites:
            favourites = [
                fav_cid for fav_cid in favourites
                if fav_cid != cid
            ]
        else:
            favourites = favourites + [cid]

        persistent.favourite_character_ids = favourites
        renpy.save_persistent()
        renpy.restart_interaction()

    def get_selectable_character_ids(favourites_only=False):
        selectable = [
            cid for cid in character_ids
            if get_char_image(cid) is not None
        ]
        if favourites_only:
            favourites = set(get_favourite_character_ids())
            selectable = [
                cid for cid in selectable
                if cid in favourites
            ]
        return selectable

    def get_character_select_page_count(favourites_only=False):
        selectable_count = len(get_selectable_character_ids(favourites_only))
        return max(1, (selectable_count + CHARACTER_SELECT_PAGE_SIZE - 1) // CHARACTER_SELECT_PAGE_SIZE)

    def clamp_character_select_page(page, favourites_only=False):
        page_count = get_character_select_page_count(favourites_only)
        return min(max(int(page), 0), page_count - 1)

    def get_character_select_page_ids(page, favourites_only=False):
        page = clamp_character_select_page(page, favourites_only)
        start = page * CHARACTER_SELECT_PAGE_SIZE
        return get_selectable_character_ids(favourites_only)[start:start + CHARACTER_SELECT_PAGE_SIZE]

    def get_main_chapters():
        return main_chapter_ids

    def get_main_episodes(chapter_id):
        return main_story_map.get(chapter_id, [])

    def get_main_chapter_select_page_count():
        chapter_count = len(main_chapter_ids)
        return max(1, (chapter_count + MAIN_CHAPTER_SELECT_PAGE_SIZE - 1) // MAIN_CHAPTER_SELECT_PAGE_SIZE)

    def clamp_main_chapter_select_page(page):
        page_count = get_main_chapter_select_page_count()
        return min(max(int(page), 0), page_count - 1)

    def get_main_chapter_select_page_ids(page):
        page = clamp_main_chapter_select_page(page)
        start = page * MAIN_CHAPTER_SELECT_PAGE_SIZE
        return main_chapter_ids[start:start + MAIN_CHAPTER_SELECT_PAGE_SIZE]

    def get_events():
        return event_ids

    def get_event_episodes(event_id):
        return event_story_map.get(event_id, [])

    def get_event_title(event_id):
        return event_title_map.get(event_id, "")

    def get_event_icon(event_id):
        return event_icon_map.get(event_id)

    def get_event_select_page_count():
        count = len(event_ids)
        return max(1, (count + EVENT_SELECT_PAGE_SIZE - 1) // EVENT_SELECT_PAGE_SIZE)

    def clamp_event_select_page(page):
        count = get_event_select_page_count()
        return min(max(int(page), 0), count - 1)

    def get_event_select_page_ids(page):
        page = clamp_event_select_page(page)
        start = page * EVENT_SELECT_PAGE_SIZE
        return event_ids[start:start + EVENT_SELECT_PAGE_SIZE]


default character_select_page = 0
default character_select_favourites_only = False
default character_select_favourites_page = 0
default main_chapter_select_page = 0
default event_story_select_page = 0


screen character_select():
    modal True
    zorder 150

    $ page_variable = "character_select_favourites_page" if character_select_favourites_only else "character_select_page"
    $ raw_page = character_select_favourites_page if character_select_favourites_only else character_select_page
    $ page = clamp_character_select_page(raw_page, character_select_favourites_only)
    $ page_count = get_character_select_page_count(character_select_favourites_only)
    $ page_ids = get_character_select_page_ids(page, character_select_favourites_only)

    key "game_menu" action Return(None)

    add gui.main_menu_background

    frame:
        style "game_menu_outer_frame"

        hbox:
            frame:
                style "game_menu_navigation_frame"

            frame:
                style "game_menu_content_frame"

                vbox:
                    spacing 10
                    xalign 0.5

                    hbox:
                        spacing 16
                        xalign 0.5

                        textbutton _("All Characters"):
                            ysize 48
                            selected not character_select_favourites_only
                            action SetVariable("character_select_favourites_only", False)

                        textbutton _("Favourites Only"):
                            ysize 48
                            selected character_select_favourites_only
                            action SetVariable("character_select_favourites_only", True)

                    grid CHARACTER_SELECT_COLS CHARACTER_SELECT_ROWS:
                        spacing CHARACTER_SELECT_GRID_SPACING

                        for cid in page_ids:
                            $ char_image = get_char_image(cid)
                            $ favourite_selected = is_character_favourite(cid)
                            $ favourite_label = _("Favourited") if favourite_selected else _("Favourite")
                            fixed:
                                xysize (CHARACTER_SELECT_TILE_WIDTH, CHARACTER_SELECT_TILE_HEIGHT)

                                button:
                                    xysize (CHARACTER_SELECT_TILE_WIDTH, CHARACTER_SELECT_TILE_HEIGHT)
                                    background "#00000033"
                                    hover_background "#ffffff22"
                                    selected_background "#ffffff33"
                                    action Return(cid)
                                    tooltip get_char_name(cid)

                                    add char_image:
                                        xysize (CHARACTER_SELECT_TILE_WIDTH, CHARACTER_SELECT_TILE_HEIGHT)
                                        fit "contain"

                                textbutton favourite_label:
                                    xysize (150, 36)
                                    xalign 1.0
                                    yalign 0.0
                                    selected favourite_selected
                                    action Function(toggle_character_favourite, cid)

                        for _i in range(CHARACTER_SELECT_PAGE_SIZE - len(page_ids)):
                            null width CHARACTER_SELECT_TILE_WIDTH height CHARACTER_SELECT_TILE_HEIGHT

                    hbox:
                        spacing 24
                        xalign 0.5

                        textbutton _("Previous"):
                            ysize 48
                            sensitive page > 0
                            action SetVariable(page_variable, page - 1)

                        text _("Page {} / {}".format(page + 1, page_count)):
                            yalign 0.5
                            color "#ffffff"

                        textbutton _("Next"):
                            ysize 48
                            sensitive page + 1 < page_count
                            action SetVariable(page_variable, page + 1)

    label _("Select Character"):
        style "game_menu_label"

    textbutton _("Main Menu"):
        style "return_button"
        action Return(None)


screen scenario_select(char_id):
    modal True
    zorder 150

    key "game_menu" action Return(None)

    $ char_name = get_char_name(char_id)
    $ scenarios = get_scenarios(char_id)
    $ fullbody_images = get_char_fullbody_images(char_id)
    $ halfbody_groups = get_char_halfbody_images(char_id)

    add Solid("#020303")

    frame:
        style "game_menu_outer_frame"
        background None

        hbox:
            frame:
                xsize SCENARIO_SELECT_NAV_WIDTH
                yfill True
                background None

            frame:
                style "game_menu_content_frame"

                hbox:
                    spacing 36

                    viewport:
                        xsize SCENARIO_LIST_WIDTH
                        scrollbars None
                        mousewheel True
                        draggable True
                        pagekeys True
                        side_yfill True

                        vbox:
                            spacing 10

                            for idx in scenarios:
                                textbutton "Scenario {}".format(idx):
                                    action Return(idx)
                                    xfill True

                                $ event_images = get_scenario_event_images(char_id, idx)
                                if idx in SCENARIO_EVENT_PREVIEW_INDICES and event_images:
                                    button:
                                        xysize (SCENARIO_EVENT_PREVIEW_WIDTH, SCENARIO_EVENT_PREVIEW_HEIGHT)
                                        background "#00000033"
                                        hover_background "#ffffff22"
                                        action Show("event_cg_viewer", event_images=event_images)
                                        tooltip _("Event CG")

                                        add event_images[0]:
                                            xysize (SCENARIO_EVENT_PREVIEW_WIDTH, SCENARIO_EVENT_PREVIEW_HEIGHT)
                                            fit "contain"

                                        text _("Press Image for CG View"):
                                            xalign 0.5
                                            yalign 1.0
                                            size 14
                                            color "#ffffff"
                                            outlines [(2, "#000000cc", 0, 0)]

                    fixed:
                        xfill True
                        yfill True

                        if fullbody_images or halfbody_groups:
                            text _("Gallery"):
                                xpos 0.5
                                xanchor 0.5
                                ypos -50
                                size 36
                                color "#ffffff"

                            vpgrid:
                                cols 3
                                spacing 18
                                xalign 0.5
                                ypos 20
                                scrollbars "vertical"
                                mousewheel True
                                draggable True
                                pagekeys True
                                side_yfill True

                                for stand_image in fullbody_images:
                                    button:
                                        xysize (310, 190)
                                        background "#00000000"
                                        hover_background "#ffffff22"
                                        action Show("stand_cg_viewer", stand_image=stand_image)

                                        add stand_image:
                                            xysize (310, 190)
                                            fit "contain"

                                for first_image, variant_images in halfbody_groups:
                                    button:
                                        xysize (310, 190)
                                        background "#00000000"
                                        hover_background "#ffffff22"
                                        action Show("event_cg_viewer", event_images=variant_images)

                                        add first_image:
                                            xysize (310, 190)
                                            fit "contain"

    label _("Scenarios: {}".format(char_name)):
        style "game_menu_label"

    textbutton _("Back"):
        style "return_button"
        action Return(None)


screen stand_cg_viewer(stand_image):
    modal True
    zorder 250

    key "game_menu" action Hide("stand_cg_viewer")
    key "dismiss" action Hide("stand_cg_viewer")

    button:
        xfill True
        yfill True
        background "#000000e6"
        hover_background "#000000e6"
        action Hide("stand_cg_viewer")

        add stand_image:
            xysize (1920, 1080)
            fit "contain"
            xalign 0.5
            yalign 0.5


screen event_cg_viewer(event_images, image_index=0):
    modal True
    zorder 250

    $ visible_index = min(max(image_index, 0), len(event_images) - 1)
    $ next_action = Show("event_cg_viewer", event_images=event_images, image_index=visible_index + 1) if visible_index + 1 < len(event_images) else Hide("event_cg_viewer")

    key "game_menu" action Hide("event_cg_viewer")
    key "dismiss" action Hide("event_cg_viewer")

    button:
        xfill True
        yfill True
        background "#000000e6"
        hover_background "#000000e6"
        action next_action

        add event_images[visible_index]:
            xysize (1920, 1080)
            fit "contain"
            xalign 0.5
            yalign 0.5


screen main_story_select():
    modal True
    zorder 150

    $ page = clamp_main_chapter_select_page(main_chapter_select_page)
    $ page_count = get_main_chapter_select_page_count()
    $ page_ids = get_main_chapter_select_page_ids(page)

    key "game_menu" action Return(None)

    add gui.main_menu_background

    frame:
        style "game_menu_outer_frame"

        hbox:
            frame:
                style "game_menu_navigation_frame"

            frame:
                style "game_menu_content_frame"

                vbox:
                    spacing 10
                    xalign 0.5

                    grid MAIN_CHAPTER_SELECT_COLS MAIN_CHAPTER_SELECT_ROWS:
                        spacing 8

                        for chapter_id in page_ids:
                            $ episodes = get_main_episodes(chapter_id)
                            button:
                                xysize (MAIN_CHAPTER_SELECT_TILE_WIDTH, MAIN_CHAPTER_SELECT_TILE_HEIGHT)
                                background "#00000033"
                                hover_background "#ffffff22"
                                selected_background "#ffffff33"
                                action Return(chapter_id)

                                text _("Chapter {}".format(chapter_id)):
                                    xalign 0.5
                                    yalign 0.5
                                    color "#ffffff"
                                    hover_color gui.hover_color

                        for _i in range(MAIN_CHAPTER_SELECT_PAGE_SIZE - len(page_ids)):
                            null width MAIN_CHAPTER_SELECT_TILE_WIDTH height MAIN_CHAPTER_SELECT_TILE_HEIGHT

                    hbox:
                        spacing 24
                        xalign 0.5

                        textbutton _("Previous"):
                            ysize 48
                            sensitive page > 0
                            action SetVariable("main_chapter_select_page", page - 1)

                        text _("Page {} / {}".format(page + 1, page_count)):
                            yalign 0.5
                            color "#ffffff"

                        textbutton _("Next"):
                            ysize 48
                            sensitive page + 1 < page_count
                            action SetVariable("main_chapter_select_page", page + 1)

    label _("Main Story"):
        style "game_menu_label"

    textbutton _("Main Menu"):
        style "return_button"
        action Return(None)


screen main_story_episode_select(chapter_id):
    modal True
    zorder 150

    key "game_menu" action Return(None)

    $ episodes = get_main_episodes(chapter_id)

    add Solid("#020303")

    frame:
        style "game_menu_outer_frame"
        background None

        hbox:
            frame:
                xsize SCENARIO_SELECT_NAV_WIDTH
                yfill True
                background None

            frame:
                style "game_menu_content_frame"

                viewport:
                    scrollbars None
                    mousewheel True
                    draggable True
                    pagekeys True
                    side_yfill True

                    vbox:
                        spacing 10

                        for episode_id in episodes:
                            textbutton _("Episode {}".format(episode_id)):
                                action Return(episode_id)
                                xfill True

    label _("Chapter {} - Episodes".format(chapter_id)):
        style "game_menu_label"

    textbutton _("Back"):
        style "return_button"
        action Return(None)


screen event_story_select():
    modal True
    zorder 150

    $ page = clamp_event_select_page(event_story_select_page)
    $ page_count = get_event_select_page_count()
    $ page_ids = get_event_select_page_ids(page)

    key "game_menu" action Return(None)

    add gui.main_menu_background

    frame:
        style "game_menu_outer_frame"

        hbox:
            frame:
                style "game_menu_navigation_frame"

            frame:
                style "game_menu_content_frame"

                vbox:
                    spacing 10
                    xalign 0.5

                    grid EVENT_SELECT_COLS EVENT_SELECT_ROWS:
                        spacing 8

                        for event_id in page_ids:
                            $ event_icon = get_event_icon(event_id)
                            $ event_title = get_event_title(event_id)
                            $ event_tooltip = event_title if event_title else "Event {}".format(event_id)
                            button:
                                xysize (EVENT_SELECT_TILE_WIDTH, EVENT_SELECT_TILE_HEIGHT)
                                background "#00000033"
                                hover_background "#ffffff22"
                                selected_background "#ffffff33"
                                action Return(event_id)
                                tooltip event_tooltip

                                if event_icon:
                                    add event_icon:
                                        xysize (EVENT_SELECT_TILE_WIDTH, EVENT_SELECT_TILE_HEIGHT)
                                        fit "contain"
                                else:
                                    text _("Event {}".format(event_id)):
                                        xalign 0.5
                                        yalign 0.5
                                        color "#ffffff"
                                        hover_color gui.hover_color

                        for _i in range(EVENT_SELECT_PAGE_SIZE - len(page_ids)):
                            null width EVENT_SELECT_TILE_WIDTH height EVENT_SELECT_TILE_HEIGHT

                    hbox:
                        spacing 24
                        xalign 0.5

                        textbutton _("Previous"):
                            ysize 48
                            sensitive page > 0
                            action SetVariable("event_story_select_page", page - 1)

                        text _("Page {} / {}".format(page + 1, page_count)):
                            yalign 0.5
                            color "#ffffff"

                        textbutton _("Next"):
                            ysize 48
                            sensitive page + 1 < page_count
                            action SetVariable("event_story_select_page", page + 1)

    label _("Event Stories"):
        style "game_menu_label"

    textbutton _("Main Menu"):
        style "return_button"
        action Return(None)


screen event_story_episode_select(event_id):
    modal True
    zorder 150

    key "game_menu" action Return(None)

    $ episodes = get_event_episodes(event_id)
    $ event_title = get_event_title(event_id)
    $ header_text = "Event {}".format(event_id)

    add Solid("#020303")

    frame:
        style "game_menu_outer_frame"
        background None

        hbox:
            frame:
                xsize SCENARIO_SELECT_NAV_WIDTH
                yfill True
                background None

            frame:
                style "game_menu_content_frame"

                vbox:
                    if event_title:
                        text event_title:
                            xalign 0.5
                            size 28
                            color "#ffffff"
                            outlines [(2, "#000000cc", 0, 0)]
                            ypos 10

                    viewport:
                        scrollbars None
                        mousewheel True
                        draggable True
                        pagekeys True
                        side_yfill True

                        vbox:
                            spacing 10

                            if event_title:
                                null height 40

                            for episode_id in episodes:
                                textbutton _("Episode {}".format(episode_id)):
                                    action Return(episode_id)
                                    xfill True

    label _("{} - Episodes".format(header_text)):
        style "game_menu_label"

    textbutton _("Back"):
        style "return_button"
        action Return(None)
