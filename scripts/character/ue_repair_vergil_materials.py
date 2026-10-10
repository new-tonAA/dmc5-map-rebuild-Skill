import json
import traceback
from pathlib import Path

import unreal

from workflow_config import settings, ue_context

ROOT = ue_context('author_work', writes=True)
DESTINATION = '/Game/DMC5/Vergil/Validation_20261010/Materials'
PARAMETERS = ('BaseColorTex', 'NormalTex', 'RoughnessTex', 'OpacityTex')
REPORT = {'parents': [], 'instances': [], 'beforeOverrides': [], 'afterOverrides': []}


def checkpoint(label):
    REPORT['progress'] = label
    (ROOT / 'ue_vergil_material_repair_progress.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
    unreal.log('[Vergil material] ' + label)


def texture_info(texture):
    return {'path': texture.get_path_name(), 'srgb': bool(texture.get_editor_property('srgb')),
            'compression': str(texture.get_editor_property('compression_settings'))}


def sampler_for(texture):
    compression = texture.get_editor_property('compression_settings')
    if compression == unreal.TextureCompressionSettings.TC_NORMALMAP:
        return unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL
    if compression == unreal.TextureCompressionSettings.TC_MASKS:
        return unreal.MaterialSamplerType.SAMPLERTYPE_MASKS
    if compression == unreal.TextureCompressionSettings.TC_GRAYSCALE:
        return (unreal.MaterialSamplerType.SAMPLERTYPE_GRAYSCALE if texture.get_editor_property('srgb')
                else unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE)
    return (unreal.MaterialSamplerType.SAMPLERTYPE_COLOR if texture.get_editor_property('srgb')
            else unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)


def main():
    library = unreal.MaterialEditingLibrary
    mesh = unreal.load_asset('/Game/DMC5/Vergil/Meshes/SK_DMC5_Vergil')
    slots = mesh.get_editor_property('materials')
    parents = {}
    instances = []
    manifest = json.loads(Path(settings()['material_manifest']).read_text(encoding='utf-8'))
    for slot in slots:
        original = slot.get_editor_property('material_interface')
        slot_name = str(slot.get_editor_property('imported_material_slot_name'))
        checkpoint('begin ' + slot_name)
        if not isinstance(original, unreal.MaterialInstanceConstant) or not original.get_path_name().startswith('/Game/DMC5/Vergil/Materials/'):
            raise RuntimeError('Unexpected original Vergil material: ' + str(original))
        if slot_name not in manifest:
            raise RuntimeError('Missing exact source material slot: ' + slot_name)
        source = manifest[slot_name]
        textures = {parameter: library.get_material_instance_texture_parameter_value(original, parameter) for parameter in PARAMETERS}
        for parameter, role in (('BaseColorTex', 'basecolor'), ('NormalTex', 'normal'), ('RoughnessTex', 'roughness'), ('OpacityTex', 'opacity')):
            filename = source.get(role)
            texture = textures[parameter]
            if filename and (not texture or texture.get_name() != Path(filename).stem):
                raise RuntimeError('Source texture mismatch: ' + slot_name + ' ' + parameter)
            if texture and parameter == 'BaseColorTex' and not texture.get_editor_property('srgb'):
                raise RuntimeError('Base color incorrectly linear: ' + texture.get_path_name())
            if filename and parameter in ('RoughnessTex', 'OpacityTex') and texture.get_editor_property('srgb'):
                raise RuntimeError('Data texture incorrectly sRGB: ' + texture.get_path_name())
        old_parent = original.get_editor_property('parent')
        if not old_parent or not old_parent.get_path_name().startswith('/Game/DMC5/Character/Materials/M_DMC5Char_'):
            raise RuntimeError('Unexpected shared parent')
        key = old_parent.get_name()
        if key not in parents:
            name = key.replace('M_DMC5Char_', 'M_Vergil_') + '_SamplerFix'
            path = DESTINATION + '/' + name
            parent = unreal.load_asset(path)
            if not parent:
                parent = unreal.EditorAssetLibrary.duplicate_asset(old_parent.get_path_name(), path)
            if not parent:
                raise RuntimeError('Cannot duplicate bounded character parent')
            changes = []
            for expression in library.get_material_expressions(parent):
                if isinstance(expression, unreal.MaterialExpressionTextureSampleParameter2D):
                    parameter = str(expression.get_editor_property('parameter_name'))
                    old_texture = expression.get_editor_property('texture')
                    texture = textures.get(parameter) or old_texture
                    if not texture:
                        raise RuntimeError('Parent texture parameter has no default: ' + parameter)
                    before = str(expression.get_editor_property('sampler_type'))
                    sampler = sampler_for(texture)
                    expression.set_editor_property('texture', texture)
                    expression.set_editor_property('sampler_type', sampler)
                    changes.append({'parameter': parameter, 'oldSampler': before, 'newSampler': str(sampler),
                                    'defaultTexture': texture_info(texture)})
            parent.set_editor_property('used_with_skeletal_mesh', True)
            errors = library.recompile_material(parent)
            if errors:
                raise RuntimeError('Corrected material compile errors: ' + str(errors))
            if not unreal.EditorAssetLibrary.save_loaded_asset(parent, False):
                raise RuntimeError('Cannot save corrected parent')
            parents[key] = parent
            REPORT['parents'].append({'original': old_parent.get_path_name(), 'corrected': parent.get_path_name(),
                                       'expressions': changes, 'compileErrors': list(errors)})
            checkpoint('compiled ' + name)
        new_name = original.get_name() + '_SamplerFix'
        new_path = DESTINATION + '/' + new_name
        instance = unreal.load_asset(new_path)
        if not instance:
            instance = unreal.EditorAssetLibrary.duplicate_asset(original.get_path_name(), new_path)
        library.set_material_instance_parent(instance, parents[key])
        if not unreal.EditorAssetLibrary.save_loaded_asset(instance, False):
            raise RuntimeError('Cannot save corrected instance')
        info = {'slot': slot_name, 'original': original.get_path_name(), 'corrected': instance.get_path_name(),
                'textures': {}, 'scalars': {}}
        for parameter, expected in textures.items():
            actual = library.get_material_instance_texture_parameter_value(instance, parameter)
            if actual != expected:
                raise RuntimeError('Duplicate material changed texture: ' + slot_name + ' ' + parameter)
            if actual:
                info['textures'][parameter] = texture_info(actual)
        for parameter in ('Metallic', 'RoughnessScale', 'RoughnessBias', 'Specular'):
            before = library.get_material_instance_scalar_parameter_value(original, parameter)
            after = library.get_material_instance_scalar_parameter_value(instance, parameter)
            if before != after:
                raise RuntimeError('Duplicate material changed scalar: ' + parameter)
            info['scalars'][parameter] = after
        REPORT['instances'].append(info)
        instances.append(instance)
        checkpoint('saved ' + slot_name)
    blueprint_path = '/Game/DMC5/Vergil/BP_DMC5VergilCharacter'
    blueprint = unreal.load_asset(blueprint_path)
    character_class = unreal.load_class(None, blueprint_path + '.BP_DMC5VergilCharacter_C')
    default = unreal.get_default_object(character_class)
    component = default.get_editor_property('mesh')
    for index, instance in enumerate(instances):
        before = component.get_material(index)
        REPORT['beforeOverrides'].append(before.get_path_name() if before else None)
        component.set_material(index, instance)
    unreal.BlueprintEditorLibrary.compile_blueprint(blueprint)
    if not unreal.EditorAssetLibrary.save_loaded_asset(blueprint, False):
        raise RuntimeError('Character override save failed')
    component = unreal.get_default_object(unreal.load_class(None, blueprint_path + '.BP_DMC5VergilCharacter_C')).get_editor_property('mesh')
    for index, instance in enumerate(instances):
        actual = component.get_material(index)
        REPORT['afterOverrides'].append(actual.get_path_name() if actual else None)
        if actual != instance:
            raise RuntimeError('Character material override did not persist')
    REPORT['status'] = 'isolated_sampler_fix_bound_verified'


try:
    main()
except Exception:
    REPORT['error'] = traceback.format_exc()
    unreal.log_error(REPORT['error'])
finally:
    (ROOT / 'ue_vergil_material_repair_result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
