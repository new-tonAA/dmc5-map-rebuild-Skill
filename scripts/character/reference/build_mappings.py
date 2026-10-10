import json
import re
import struct
from pathlib import Path

from reference_config import reference_work

ROOT = reference_work()
records = json.loads((ROOT / 'pdb_schema.json').read_text(encoding='utf-8'))
types = {record['name']: record for record in records if record['tag'] == 11}
for record in records:
    if record['tag'] != 10:
        continue
    match = re.match(r'\?(\w+)@(Z_Construct_(?:UClass_[UA]|UScriptStruct_F|UEnum_)\w+_Statics)@@', record['name'])
    if not match:
        continue
    member_name, owner_name = match.groups()
    if member_name.endswith('_SetBit'):
        continue
    parameter = re.search(r'@@2U(F\w+)@UECodeGen_Private@@', record['name'])
    owner = types.setdefault(owner_name, {'name': owner_name, 'tag': 11, 'children': []})
    if not any(child['name'] == member_name for child in owner['children']):
        owner['children'].append({'name': member_name, 'tag': 7, 'rva': record['rva'],
                                  'type': {'name': 'UECodeGen_Private::' + parameter.group(1) if parameter else ''}})
image = (ROOT / 'reference_binary' / 'GuaMayCry.exe').read_bytes()
pe_offset = struct.unpack_from('<I', image, 0x3C)[0]
section_count = struct.unpack_from('<H', image, pe_offset + 6)[0]
optional_size = struct.unpack_from('<H', image, pe_offset + 20)[0]
image_base = struct.unpack_from('<Q', image, pe_offset + 24 + 24)[0]
section_table = pe_offset + 24 + optional_size
sections = []
for index in range(section_count):
    offset = section_table + index * 40
    virtual_size, virtual_address, raw_size, raw_offset = struct.unpack_from('<IIII', image, offset + 8)
    sections.append((virtual_address, max(virtual_size, raw_size), raw_offset))


def rva_offset(address):
    for start, size, raw in sections:
        if start <= address < start + size:
            return raw + address - start
    raise ValueError(f'RVA outside image: {address:x}')


def read(address, format_string):
    return struct.unpack_from(format_string, image, rva_offset(address))[0]


def read_string(pointer):
    offset = rva_offset(pointer - image_base)
    end = image.index(0, offset)
    return image[offset:end].decode('utf-8')


def offset_of(type_name, member_name):
    member = next(item for item in types[type_name]['children'] if item['name'] == member_name)
    return member['offset']


functions = {}
for record in records:
    if record['tag'] != 10:
        continue
    match = re.match(r'\?Z_Construct_UScriptStruct_(F\w+)@@', record['name'])
    if match:
        functions[record['rva']] = ('struct', match.group(1)[1:])
    match = re.match(r'\?Z_Construct_UEnum_\w+_(E\w+)@@', record['name'])
    if match:
        functions[record['rva']] = ('enum', match.group(1))
    match = re.match(r'\?Z_Construct_UClass_([UA]\w+?)(?:_NoRegister)?@@', record['name'])
    if match:
        functions[record['rva']] = ('class', match.group(1)[1:])

enum_types = {record['name']: record for record in records if record['tag'] == 12}
enum_maps = {name: {str(child['value']): child['name'] for child in record['children'] if 'value' in child}
             for name, record in enum_types.items()}
for owner_name, owner in types.items():
    if not owner_name.startswith('Z_Construct_UEnum_'):
        continue
    members = {member['name']: member for member in owner['children']}
    if 'Enumerators' not in members or 'EnumParams' not in members:
        continue
    params = members['EnumParams']['rva']
    enum_name = read_string(read(params + offset_of('UECodeGen_Private::FEnumParams', 'NameUTF8'), '<Q'))
    count = read(params + offset_of('UECodeGen_Private::FEnumParams', 'NumEnumerators'), '<H')
    enumerators = members['Enumerators']['rva']
    enum_maps[enum_name] = {str(read(enumerators + index * 16 + 8, '<q')):
                           read_string(read(enumerators + index * 16, '<Q')).split('::')[-1]
                           for index in range(count)}
primitive = {0: 'ByteProperty', 1: 'Int8Property', 2: 'Int16Property', 3: 'IntProperty',
             4: 'Int64Property', 5: 'UInt16Property', 6: 'UInt32Property', 7: 'UInt64Property',
             10: 'FloatProperty', 11: 'DoubleProperty', 12: 'BoolProperty', 13: 'SoftClassProperty',
             14: 'WeakObjectProperty', 15: 'LazyObjectProperty', 16: 'SoftObjectProperty',
             17: 'ClassProperty', 18: 'ObjectProperty', 19: 'InterfaceProperty', 20: 'NameProperty',
             21: 'StrProperty', 22: 'ArrayProperty', 23: 'MapProperty', 24: 'SetProperty',
             25: 'StructProperty', 26: 'DelegateProperty', 27: 'MulticastInlineDelegateProperty',
             28: 'MulticastSparseDelegateProperty', 29: 'TextProperty', 30: 'EnumProperty',
             31: 'FieldPathProperty', 32: 'DoubleProperty', 33: 'OptionalProperty',
             35: 'Utf8StrProperty', 36: 'AnsiStrProperty'}
all_properties = {}
property_owners = {}
owners = []
for name, record in types.items():
    if not re.match(r'^Z_Construct_(UScriptStruct_F|UClass_[UA])\w+_Statics$', name):
        continue
    members = {member['name']: member for member in record['children']}
    properties = [member for member in record['children'] if member['name'].startswith('NewProp_') and member['rva']]
    if 'StructParams' not in members and 'ClassParams' not in members:
        continue
    for member in properties:
        all_properties[member['rva']] = member
        property_owners[member['rva']] = {prop['name']: prop for prop in properties}
    owners.append((name, record, members, properties))


def property_info(address, depth=0):
    if depth > 5:
        raise ValueError('nested property depth exceeded')
    member = all_properties[address]
    parameter_type = member['type']['name']
    flags = read(address + offset_of(parameter_type, 'Flags'), '<B') & 0x3F
    property_name = read_string(read(address, '<Q'))
    mapping = {'type': primitive[flags]}
    if flags == 0 and parameter_type.endswith('FBytePropertyParams'):
        pointer = read(address + offset_of(parameter_type, 'EnumFunc'), '<Q')
        if pointer and pointer - image_base in functions:
            mapping['enumName'] = functions[pointer - image_base][1]
            mapping['type'] = 'EnumProperty'
            mapping['innerType'] = {'type': 'ByteProperty'}
    elif flags == 25:
        pointer = read(address + offset_of(parameter_type, 'ScriptStructFunc'), '<Q')
        mapping['structType'] = functions[pointer - image_base][1]
    elif flags == 30:
        pointer = read(address + offset_of(parameter_type, 'EnumFunc'), '<Q')
        mapping['enumName'] = functions[pointer - image_base][1]
        underlying = property_owners[address].get(member['name'] + '_Underlying')
        mapping['innerType'] = property_info(underlying['rva'], depth + 1)['mappingType'] if underlying else {'type': 'ByteProperty'}
    elif flags in (22, 24, 33):
        inner = property_owners[address].get(member['name'] + '_Inner') or property_owners[address].get(member['name'] + '_ElementProp')
        if inner is None:
            raise ValueError('No inner property for ' + member['name'])
        mapping['innerType'] = property_info(inner['rva'], depth + 1)['mappingType']
    elif flags == 23:
        key = property_owners[address][member['name'] + '_Key_KeyProp']
        value = property_owners[address][member['name'] + '_ValueProp']
        mapping['innerType'] = property_info(key['rva'], depth + 1)['mappingType']
        mapping['valueType'] = property_info(value['rva'], depth + 1)['mappingType']
    return {'name': property_name, 'arraySize': read(address + offset_of(parameter_type, 'ArrayDim'), '<H'),
            'mappingType': mapping, 'flags': read(address + offset_of(parameter_type, 'PropertyFlags'), '<Q'),
            'rva': address}


schemas = []
errors = []
for owner_name, record, members, properties in owners:
    match = re.match(r'^Z_Construct_(UScriptStruct_F|UClass_[UA])(\w+)_Statics$', owner_name)
    schema_name = match.group(2)
    pointer_table = members.get('PropPointers', {}).get('rva', 0)
    ordered = []
    try:
        if 'StructParams' in members:
            parameter_address = members['StructParams']['rva']
            declared_properties = read(parameter_address + offset_of('UECodeGen_Private::FStructParams', 'NumProperties'), '<H')
        else:
            parameter_address = members['ClassParams']['rva']
            counts = read(parameter_address + offset_of('UECodeGen_Private::FClassParams', 'NumProperties'), '<I')
            declared_properties = (counts >> 15) & 0x7FF
        if declared_properties and not pointer_table:
            raise ValueError('Property table missing')
        for index in range(declared_properties):
            pointer = read(pointer_table + index * 8, '<Q')
            address = pointer - image_base
            if address not in all_properties:
                raise ValueError(f'Unknown reflected property at RVA {address:x}')
            member = all_properties[address]
            if member['name'].endswith(('_Underlying', '_Inner', '_ElementProp', '_KeyProp', '_ValueProp')):
                continue
            prop = property_info(address)
            if prop['flags'] & 0x0000000800000000:
                continue
            prop['index'] = sum(item['arraySize'] for item in ordered)
            ordered.append(prop)
        super_type = None
        cpp_name = ('F' if match.group(1).startswith('UScriptStruct') else match.group(1)[-1]) + schema_name
        if cpp_name in types:
            base = next((child for child in types[cpp_name]['children'] if child['tag'] == 18), None)
            if base and base['type']:
                super_type = base['type']['name'][1:]
        if 'DependentSingletons' in members:
            dependencies = members['DependentSingletons']['rva']
            base_function = functions.get(read(dependencies, '<Q') - image_base)
            if base_function and base_function[0] == 'class' and base_function[1] != schema_name:
                super_type = base_function[1]
        if 'StructParams' in members:
            params = members['StructParams']['rva']
            base_pointer = read(params + offset_of('UECodeGen_Private::FStructParams', 'SuperFunc'), '<Q')
            base_function = functions.get(base_pointer - image_base)
            if base_function and base_function[0] == 'struct' and base_function[1] != schema_name:
                super_type = base_function[1]
        schemas.append({'name': schema_name, 'superType': super_type,
                        'propertyCount': sum(item['arraySize'] for item in ordered), 'properties': ordered})
    except (KeyError, ValueError) as error:
        errors.append({'name': schema_name, 'error': str(error)})

output = {'schemas': schemas, 'enums': enum_maps, 'errors': errors, 'imageBase': image_base,
          'source': {'pdb': 'D:/GuaMayCry_Extract/bin/GuaMayCry.pdb',
                     'executable': str(ROOT / 'reference_binary' / 'GuaMayCry.exe'),
                     'scope': 'This exact packaged build; unresolved schemas are listed explicitly'}}
(ROOT / 'mappings.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
print(f'Mapped {len(schemas)} types, {len(enum_maps)} enums; unresolved types {len(errors)}')
for schema in schemas:
    if schema['name'] in ('VergilActionBlueprint', 'VergilActionTreeNode', 'VergilActionTreeCondition', 'Skeleton', 'SkeletalMesh', 'AnimSequence'):
        print(schema['name'], schema['propertyCount'], [(prop['index'], prop['name'], prop['mappingType']) for prop in schema['properties']])
