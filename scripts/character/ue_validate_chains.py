import json
import math
import os
import time
import traceback
from pathlib import Path

import unreal

from workflow_config import ue_context

ROOT = ue_context('chain_work', validation=True)
SOURCE_MATERIALS = os.environ.get('DMC5_CHAIN_CAPTURE_STYLE') == 'source'
RUN_TAG = os.environ.get('DMC5_CHAIN_RUN_TAG', 'variable')
OUTPUT = ROOT / (('ue_chain_source_video_' if SOURCE_MATERIALS else 'ue_chain_diagnostic_video_') + RUN_TAG)
OUTPUT.mkdir(exist_ok=True)
FRAMES = OUTPUT / 'frames'
FRAMES.mkdir(exist_ok=True)
MAP = '/Game/Maps/M2_Arcade_Vergil'
STAGES = (('Off_Idle', 0.0), ('Off_Walk', 185.537), ('Off_Run', 500.0), ('Off_Stop', 0.0),
          ('On_Idle', 0.0), ('On_Walk', 185.537), ('On_Run', 500.0), ('On_Stop', 0.0),
          ('On_Turn', 0.0), ('On_Teleport', 0.0))
REPORT = {'map': MAP, 'samples': [], 'captures': [], 'transitions': [], 'runTag': RUN_TAG,
          'captureStyle': 'source' if SOURCE_MATERIALS else 'diagnostic'}
STATE = {'started': time.monotonic(), 'phase': 'warm', 'handle': None, 'stage': -1}


def vector(value):
    return [value.x, value.y, value.z]


def finish(error=None):
    if error:
        REPORT['error'] = error
        unreal.log_error(error)
    if STATE['handle']:
        unreal.unregister_slate_post_tick_callback(STATE['handle'])
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play()
    result_name = ('ue_chain_source_result_' if SOURCE_MATERIALS else 'ue_chain_video_result_') + RUN_TAG + '.json'
    (ROOT / result_name).write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
    unreal.EditorPythonScripting.set_keep_python_script_alive(False)


def prepare():
    subsystem = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    unreal.SystemLibrary.execute_console_command(None, 'Slate.bAllowThrottling 0')
    unreal.SystemLibrary.execute_console_command(None, 't.IdleWhenNotForeground 0')
    if not subsystem.load_level(MAP):
        raise RuntimeError('Vergil validation map load failed')
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    settings = world.get_world_settings()
    game_mode = settings.get_editor_property('default_game_mode')
    REPORT['gameModeOverride'] = game_mode.get_path_name() if game_mode else None
    if not game_mode or 'BP_DMC5VergilGameMode' not in game_mode.get_path_name():
        raise RuntimeError('Unexpected validation GameMode')
    actors = unreal.GameplayStatics.get_all_actors_of_class(world, unreal.Light)
    REPORT['editorLightCount'] = len(actors)
    STATE['editor_world'] = world
    STATE['started'] = time.monotonic()


def update_capture_camera():
    character = STATE['character']
    location = character.get_actor_location()
    forward = character.get_actor_forward_vector()
    right = character.get_actor_right_vector()
    center = location + unreal.Vector(0, 0, -5)
    camera_location = center - right * 400
    rotation = unreal.MathLibrary.find_look_at_rotation(camera_location, center)
    STATE['capture_actor'].set_actor_location_and_rotation(camera_location, rotation, False, False)


def capture_frame(label):
    character = STATE['character']
    update_capture_camera()
    STATE['capture'].capture_scene()
    STATE['pending_capture'] = {'label': label, 'location': vector(character.get_actor_location()),
                                'forward': vector(character.get_actor_forward_vector())}
    STATE['wait_until'] = time.monotonic() + 0.3
    STATE['phase'] = 'write'


def initialize_runtime(world):
    character = unreal.GameplayStatics.get_player_character(world, 0)
    if not character or 'BP_DMC5VergilCharacter' not in character.get_class().get_path_name():
        raise RuntimeError('Wrong PIE player character: ' + str(character))
    component = character.get_component_by_class(unreal.SkeletalMeshComponent)
    if not isinstance(component.get_anim_instance(), unreal.DMC5LocomotionAnimInstance):
        raise RuntimeError('Native locomotion instance was not created')
    movement = character.get_component_by_class(unreal.CharacterMovementComponent)
    if not component.get_anim_instance().get_editor_property('chain_data'):
        raise RuntimeError('Runtime chain data missing')
    mesh = component.get_skeletal_mesh_asset()
    REPORT['playerClass'] = character.get_class().get_path_name()
    REPORT['playerMesh'] = mesh.get_path_name() if mesh else None
    REPORT['spawnLocation'] = vector(character.get_actor_location())
    STATE.update({'world': world, 'character': character, 'component': component, 'movement': movement})
    unreal.GameplayStatics.set_game_paused(world, False)
    STATE['last_clock_log'] = 0.0
    STATE['started'] = time.monotonic()
    capture_actor = unreal.DMC5AnimationValidationLibrary.spawn_runtime_capture(character)
    if not capture_actor or capture_actor.get_world() != world:
        raise RuntimeError('Scene capture was not spawned into PIE world')
    capture = capture_actor.get_editor_property('capture_component2d')
    target = unreal.RenderingLibrary.create_render_target2d(world, 768, 960, unreal.TextureRenderTargetFormat.RTF_RGBA8)
    capture.set_editor_property('texture_target', target)
    capture.set_editor_property('capture_every_frame', False)
    capture.set_editor_property('capture_on_movement', False)
    capture.set_editor_property('always_persist_rendering_state', True)
    capture.set_editor_property('capture_source', unreal.SceneCaptureSource.SCS_SCENE_COLOR_HDR_NO_ALPHA)
    capture.set_editor_property('primitive_render_mode', unreal.SceneCapturePrimitiveRenderMode.PRM_USE_SHOW_ONLY_LIST)
    capture.show_only_component(component)
    if SOURCE_MATERIALS:
        capture.set_editor_property('unlit_viewmode', unreal.SceneCaptureUnlitViewmode.CAPTURE)
        capture.set_editor_property('show_flag_settings', [unreal.EngineShowFlagsSetting(show_flag_name='Lighting', enabled=False)])
    capture.set_editor_property('projection_type', unreal.CameraProjectionMode.ORTHOGRAPHIC)
    capture.set_editor_property('ortho_width', 210.0)
    capture.set_editor_property('use_ray_tracing_if_enabled', False)
    post = capture.get_editor_property('post_process_settings')
    post.set_editor_property('override_auto_exposure_method', True)
    post.set_editor_property('auto_exposure_method', unreal.AutoExposureMethod.AEM_MANUAL)
    post.set_editor_property('override_auto_exposure_apply_physical_camera_exposure', True)
    post.set_editor_property('auto_exposure_apply_physical_camera_exposure', False)
    post.set_editor_property('override_bloom_intensity', True)
    post.set_editor_property('bloom_intensity', 0.0)
    capture.set_editor_property('post_process_settings', post)
    material = unreal.load_asset('/Game/DMC5/Vergil/Validation_20261010/Materials/M_DiagnosticNormals')
    if not material:
        raise RuntimeError('PIE diagnostic material missing')
    colors = ((0.65, 0.3, 0.14), (0.18, 0.55, 0.8), (0.3, 0.7, 0.35), (0.7, 0.25, 0.5),
              (0.75, 0.65, 0.22), (0.3, 0.6, 0.6), (0.6, 0.45, 0.75), (0.7, 0.5, 0.35))
    if not SOURCE_MATERIALS:
        for index in range(component.get_num_materials()):
            instance = component.create_dynamic_material_instance(index, material)
            instance.set_vector_parameter_value('SlotColor', unreal.LinearColor(*colors[index % len(colors)], 1.0))
    else:
        REPORT['sourceMaterials'] = [component.get_material(index).get_path_name() for index in range(component.get_num_materials())]
        if any('SamplerFix' not in path for path in REPORT['sourceMaterials']):
            raise RuntimeError('Source materials did not persist')
    component.get_anim_instance().set_editor_property('enable_chain_simulation', False)
    STATE.update({'capture_actor': capture_actor, 'capture': capture, 'target': target, 'phase': 'next',
                  'initial_location': character.get_actor_location(), 'initial_rotation': character.get_actor_rotation(),
                  'snapshot_index': 0, 'last_video_time': -1.0, 'video_index': 0, 'pending_video': None})


def tick(delta):
    try:
        now = time.monotonic()
        if now - STATE['started'] > 600:
            raise RuntimeError('PIE validation timeout: ' + STATE['phase'])
        if STATE['phase'] == 'warm':
            if now - STATE['started'] < 10:
                return
            unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_begin_play()
            STATE['phase'] = 'await_pie'
            return
        if STATE['phase'] == 'await_pie':
            world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
            if world:
                initialize_runtime(world)
            return
        world = STATE['world']
        character = STATE['character']
        movement = STATE['movement']
        component = STATE['component']
        if STATE['stage'] >= 0:
            name, speed = STAGES[STATE['stage']]
            if speed > 0:
                character.add_movement_input(STATE['direction'], 1.0, True)
        world_time = unreal.GameplayStatics.get_time_seconds(world)
        if STATE['pending_video']:
            pending = STATE['pending_video']
            filename = FRAMES / ('frame_' + str(STATE['video_index']).zfill(5) + '.png')
            options = unreal.ImageWriteOptions(format=unreal.DesiredImageFormat.PNG, overwrite_file=True, async_=False)
            unreal.ImageWriteBlueprintLibrary.export_to_disk(STATE['target'], str(filename), options)
            pending['path'] = str(filename)
            REPORT.setdefault('videoFrames', []).append(pending)
            STATE['video_index'] += 1
            STATE['pending_video'] = None
        if STATE['phase'] != 'write' and world_time - STATE['last_video_time'] >= 0.08:
            update_capture_camera()
            STATE['capture'].capture_scene()
            STATE['pending_video'] = {'worldTime': world_time, 'stage': STAGES[max(0, STATE['stage'])][0]}
            STATE['last_video_time'] = world_time
        if STATE['phase'] == 'next':
            STATE['stage'] += 1
            if STATE['stage'] >= len(STAGES):
                enabled = [sample for sample in REPORT['samples'] if sample['chainEnabled']]
                if not enabled or max(sample['chainDisplacementCm'] for sample in enabled) < 1:
                    raise RuntimeError('Clothing simulation did not move')
                if max(item['maxCoatOffsetCm'] for item in REPORT['vertexSamples'] if item['stage'].startswith('On_')) < 1:
                    raise RuntimeError('Coat bones changed but mesh vertices did not')
                REPORT['status'] = 'chain_runtime_motion_verified'
                finish()
                return
            name, speed = STAGES[STATE['stage']]
            instance = component.get_anim_instance()
            enabled = name.startswith('On_')
            instance.set_editor_property('enable_chain_simulation', enabled)
            if name == 'On_Idle':
                character.set_actor_location_and_rotation(STATE['initial_location'], STATE['initial_rotation'], False, True)
            if name == 'On_Teleport':
                character.set_actor_location_and_rotation(character.get_actor_location() + unreal.Vector(300, 0, 0),
                                                           character.get_actor_rotation(), False, True)
            STATE['direction'] = character.get_actor_forward_vector()
            STATE['stage_start'] = unreal.GameplayStatics.get_time_seconds(world)
            STATE['last_sample'] = -1.0
            STATE['last_vertex_sample'] = -1.0
            STATE['stage_length'] = 2.0
            movement.set_editor_property('max_walk_speed', speed if speed > 0 else 500.0)
            STATE['phase'] = 'move'
            return
        if STATE['phase'] == 'move':
            elapsed = unreal.GameplayStatics.get_time_seconds(world) - STATE['stage_start']
            if name == 'On_Turn':
                rotation = character.get_actor_rotation()
                rotation.yaw += delta * 90
                character.set_actor_rotation(rotation, False)
            if now - STATE['last_clock_log'] > 1:
                STATE['last_clock_log'] = now
                REPORT['lastClock'] = {'stage': name, 'elapsed': elapsed,
                                       'realTime': unreal.GameplayStatics.get_real_time_seconds(world),
                                       'paused': unreal.GameplayStatics.is_game_paused(world)}
                unreal.log('[PIE clock] ' + str(REPORT['lastClock']))
            actual_speed = math.hypot(character.get_velocity().x, character.get_velocity().y)
            instance = component.get_anim_instance()
            if not isinstance(instance, unreal.DMC5LocomotionAnimInstance):
                raise RuntimeError('Native locomotion changed instance class')
            if elapsed > 1.2 and abs(actual_speed - speed) > 5:
                raise RuntimeError('PIE movement blocked or incorrect speed: ' + name + ' ' + str(actual_speed))
            if elapsed > 0.3 and movement.is_falling():
                raise RuntimeError('PIE player is falling: ' + name)
            if elapsed - STATE['last_sample'] >= 0.04:
                bones = {bone: vector(component.get_socket_transform(bone, unreal.RelativeTransformSpace.RTS_COMPONENT).translation)
                         for bone in ('Hip', 'Head', 'L_Foot', 'R_Foot', 'L_Hand', 'R_Hand',
                                      'CoatCloth_00_01', 'CoatCloth_00_06', 'CoatCloth_04_03', 'CoatCloth_08_03')}
                if bones['Head'][2] > 250 or bones['Head'][2] < 100:
                    raise RuntimeError('PIE deformation has invalid height: ' + str(bones['Head']))
                weights = vector(instance.get_editor_property('gait_weights'))
                state = str(instance.get_editor_property('locomotion_state'))
                if not all(math.isfinite(value) and value >= -0.0001 for value in weights) or abs(sum(weights) - 1.0) > 0.001:
                    raise RuntimeError('Invalid gait blend weights: ' + str(weights))
                matched = instance.get_editor_property('matched_distance_cm')
                traveled = instance.get_editor_property('traveled_distance_cm')
                if abs(matched - traveled) > 0.05:
                    raise RuntimeError('Root-distance matching failed: ' + str((matched, traveled)))
                rotations = {}
                for bone in bones:
                    rotation = component.get_socket_transform(bone, unreal.RelativeTransformSpace.RTS_COMPONENT).rotation
                    rotations[bone] = [rotation.x, rotation.y, rotation.z, rotation.w]
                sample = {'stage': name, 'elapsed': elapsed, 'speed': actual_speed, 'worldTime': unreal.GameplayStatics.get_time_seconds(world),
                          'state': state, 'phase': instance.get_editor_property('gait_phase'), 'weights': weights,
                          'phaseRate': instance.get_editor_property('phase_rate'), 'transitionAlpha': instance.get_editor_property('transition_alpha'),
                          'matchedDistanceCm': matched, 'traveledDistanceCm': traveled,
                          'evaluationCount': instance.get_editor_property('evaluation_count'), 'rotations': rotations,
                          'chainEnabled': instance.get_editor_property('enable_chain_simulation'),
                          'chainNodes': instance.get_editor_property('chain_simulated_nodes'),
                          'chainDisplacementCm': instance.get_editor_property('chain_max_displacement_cm'),
                          'chainLengthErrorCm': instance.get_editor_property('chain_max_length_error_cm'),
                          'chainPenetrationCm': instance.get_editor_property('chain_max_penetration_cm'),
                          'chainContacts': instance.get_editor_property('chain_collision_contacts'),
                          'chainResets': instance.get_editor_property('chain_reset_count'),
                          'resetFrame': instance.get_editor_property('chain_reset_count') > STATE.get('last_reset_count', 0),
                                          'location': vector(character.get_actor_location()), 'bones': bones,
                                          'materials': [component.get_material(index).get_path_name()
                                                        for index in range(component.get_num_materials())]}
                if REPORT['samples'] and REPORT['samples'][-1]['state'] != state:
                    REPORT['transitions'].append({'from': REPORT['samples'][-1]['state'], 'to': state,
                                                   'stage': name, 'alpha': sample['transitionAlpha'], 'phase': sample['phase']})
                REPORT['samples'].append(sample)
                STATE['last_reset_count'] = sample['chainResets']
                if elapsed - STATE['last_vertex_sample'] >= 0.3:
                    vertices = unreal.DMC5AnimationValidationLibrary.evaluate_coat_vertices(component)
                    REPORT.setdefault('vertexSamples', []).append({'stage': name, 'elapsed': elapsed,
                        'coatVertexCount': vertices.coat_vertex_count, 'maxCoatOffsetCm': vertices.max_coat_vertex_offset_cm,
                        'meanCoatOffsetCm': vertices.mean_coat_vertex_offset_cm, 'maxBodyOffsetCm': vertices.max_body_vertex_offset_cm})
                    if vertices.coat_vertex_count == 0 or vertices.max_body_vertex_offset_cm > 0.01:
                        raise RuntimeError('Clothing skinning did not isolate body: ' + str(REPORT['vertexSamples'][-1]))
                    STATE['last_vertex_sample'] = elapsed
                if sample['chainEnabled'] and sample['chainNodes'] != 69:
                    raise RuntimeError('Not all coat chain nodes evaluated: ' + str(sample['chainNodes']))
                if sample['chainDisplacementCm'] > 150 or sample['chainLengthErrorCm'] > 0.5:
                    raise RuntimeError('Coat chain exploded: ' + str((sample['chainDisplacementCm'], sample['chainLengthErrorCm'])))
                if len(REPORT['samples']) % 20 == 0:
                    (ROOT / 'ue_chain_validation_progress.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
                STATE['last_sample'] = elapsed
            if elapsed >= STATE['stage_length']:
                capture_frame(name)
            return
        if STATE['phase'] == 'write' and now >= STATE['wait_until']:
            data = STATE['pending_capture']
            filename = OUTPUT / (data['label'] + '.png')
            options = unreal.ImageWriteOptions(format=unreal.DesiredImageFormat.PNG, overwrite_file=True, async_=False)
            unreal.ImageWriteBlueprintLibrary.export_to_disk(STATE['target'], str(filename), options)
            data['path'] = str(filename)
            REPORT['captures'].append(data)
            STATE['phase'] = 'next'
    except Exception:
        finish(traceback.format_exc())


unreal.EditorPythonScripting.set_keep_python_script_alive(True)
try:
    prepare()
    STATE['handle'] = unreal.register_slate_post_tick_callback(tick)
except Exception:
    finish(traceback.format_exc())
