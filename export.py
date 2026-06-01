from exporter.audio import export_music, export_sounds, export_voices
from exporter.character_metadata import export_character_metadata
from exporter.common import prepare_audio_output_dirs, prepare_image_output_dirs
from exporter.episode_icons import export_episode_icons
from exporter.event_episode_icons import export_event_episode_icons
from exporter.event_metadata import export_event_metadata
from exporter.image_refs import (
    get_background_refs_from_json,
    get_event_refs_from_json,
    get_fullbody_stand_ids_from_json,
    get_music_refs_from_json,
    get_sound_refs_from_json,
    get_stand_refs_from_json,
    get_voice_refs_by_bundle_from_json,
)
from exporter.scenarios import export_scenario_scripts
from exporter.simple_images import export_background_images, export_event_images
from exporter.stand_images import export_fullbody_stand_images, export_stand_images


def main() -> None:
    scenario_summary = export_scenario_scripts()
    character_metadata_summary = export_character_metadata()
    prepare_image_output_dirs()
    background_summary = export_background_images(get_background_refs_from_json())
    event_summary = export_event_images(get_event_refs_from_json())
    stand_summary = export_stand_images(get_stand_refs_from_json())
    fullbody_summary = export_fullbody_stand_images(get_fullbody_stand_ids_from_json())
    episode_icon_summary = export_episode_icons()
    event_episode_icon_summary = export_event_episode_icons()
    event_metadata_summary = export_event_metadata()
    prepare_audio_output_dirs()
    music_summary = export_music(get_music_refs_from_json())
    sound_summary = export_sounds(get_sound_refs_from_json())
    voice_summary = export_voices(get_voice_refs_by_bundle_from_json())
    failures = [
        *scenario_summary.failures,
        *character_metadata_summary.failures,
        *background_summary.failures,
        *event_summary.failures,
        *stand_summary.failures,
        *fullbody_summary.failures,
        *episode_icon_summary.failures,
        *event_episode_icon_summary.failures,
        *event_metadata_summary.failures,
        *music_summary.failures,
        *sound_summary.failures,
        *voice_summary.failures,
    ]

    print(
        "Scenario script export summary: "
        f"{scenario_summary.bundles_scanned} bundles scanned, "
        f"{scenario_summary.scripts_exported} scripts exported, "
        f"{scenario_summary.non_script_objects} non-script objects skipped, "
        f"{len(failures)} failures"
    )
    print(
        "Character metadata export summary: "
        f"{character_metadata_summary.characters_found} characters found, "
        f"{character_metadata_summary.name_images_exported} nameplate images exported, "
        f"{character_metadata_summary.name_images_skipped_existing} existing nameplate images skipped, "
        f"{character_metadata_summary.missing_name_bundles} missing nameplate bundles, "
        f"{character_metadata_summary.metadata_files_written} metadata files written, "
        f"{len(character_metadata_summary.failures)} failures"
    )
    print(
        "Background image export summary: "
        f"{background_summary.refs_found} referenced, "
        f"{background_summary.bundles_scanned} bundles scanned, "
        f"{background_summary.images_exported} images exported, "
        f"{background_summary.images_skipped_existing} existing images skipped, "
        f"{len(background_summary.failures)} failures"
    )
    print(
        "Event image export summary: "
        f"{event_summary.refs_found} referenced, "
        f"{event_summary.bundles_scanned} bundles scanned, "
        f"{event_summary.images_exported} images exported, "
        f"{event_summary.images_skipped_existing} existing images skipped, "
        f"{len(event_summary.failures)} failures"
    )
    print(
        "Stand image export summary: "
        f"{stand_summary.refs_found} referenced, "
        f"{stand_summary.bundles_scanned} bundles scanned, "
        f"{stand_summary.images_exported} images exported, "
        f"{stand_summary.images_skipped_existing} existing images skipped, "
        f"{stand_summary.base_only_images_exported} base-only images exported, "
        f"{len(stand_summary.failures)} failures"
    )
    print(
        "Full-body stand image export summary: "
        f"{fullbody_summary.ids_found} referenced IDs, "
        f"{fullbody_summary.bundles_scanned} bundles scanned, "
        f"{fullbody_summary.images_exported} images exported, "
        f"{fullbody_summary.images_skipped_existing} existing images skipped, "
        f"{fullbody_summary.bundles_skipped_missing} missing bundles skipped, "
        f"{len(fullbody_summary.failures)} failures"
    )
    print(
        "Episode icon export summary: "
        f"{episode_icon_summary.bundles_scanned} bundles scanned, "
        f"{episode_icon_summary.images_exported} images exported, "
        f"{episode_icon_summary.images_skipped_existing} existing images skipped, "
        f"{len(episode_icon_summary.failures)} failures"
    )
    print(
        "Event episode icon export summary: "
        f"{event_episode_icon_summary.bundles_scanned} bundles scanned, "
        f"{event_episode_icon_summary.images_exported} images exported, "
        f"{event_episode_icon_summary.images_skipped_existing} existing images skipped, "
        f"{len(event_episode_icon_summary.failures)} failures"
    )
    print(
        "Event metadata export summary: "
        f"{event_metadata_summary.events_found} events found, "
        f"{event_metadata_summary.events_with_title} events with title, "
        f"{event_metadata_summary.events_with_icon} events with icon, "
        f"{event_metadata_summary.metadata_files_written} metadata files written, "
        f"{len(event_metadata_summary.failures)} failures"
    )
    print(
        "Music export summary: "
        f"{music_summary.refs_found} referenced, "
        f"{music_summary.bundles_scanned} bundles scanned, "
        f"{music_summary.audio_exported} audio files exported, "
        f"{music_summary.audio_skipped_existing} existing audio files skipped, "
        f"{music_summary.audio_skipped_missing} missing audio files skipped, "
        f"{len(music_summary.failures)} failures"
    )
    print(
        "Sound export summary: "
        f"{sound_summary.refs_found} referenced, "
        f"{sound_summary.bundles_scanned} bundles scanned, "
        f"{sound_summary.audio_exported} audio files exported, "
        f"{sound_summary.audio_skipped_existing} existing audio files skipped, "
        f"{sound_summary.audio_skipped_missing} missing audio files skipped, "
        f"{len(sound_summary.failures)} failures"
    )
    print(
        "Voice export summary: "
        f"{voice_summary.refs_found} referenced, "
        f"{voice_summary.bundles_scanned} bundles scanned, "
        f"{voice_summary.bundles_downloaded} bundles downloaded, "
        f"{voice_summary.audio_exported} audio files exported, "
        f"{voice_summary.audio_skipped_existing} existing audio files skipped, "
        f"{voice_summary.audio_skipped_missing} missing audio files skipped, "
        f"{len(voice_summary.failures)} failures"
    )
    for failure in failures:
        print(f"ERROR: {failure}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
