import json
import struct
from pathlib import Path

from reference_config import reference_work

ROOT = reference_work()
mapping = json.loads((ROOT / 'mappings.json').read_text(encoding='utf-8'))
type_names = [
    'ByteProperty', 'BoolProperty', 'IntProperty', 'FloatProperty', 'ObjectProperty', 'NameProperty',
    'DelegateProperty', 'DoubleProperty', 'ArrayProperty', 'StructProperty', 'StrProperty',
    'TextProperty', 'InterfaceProperty', 'MulticastDelegateProperty', 'WeakObjectProperty',
    'LazyObjectProperty', 'AssetObjectProperty', 'SoftObjectProperty', 'UInt64Property', 'UInt32Property',
    'UInt16Property', 'Int64Property', 'Int16Property', 'Int8Property', 'MapProperty', 'SetProperty',
    'EnumProperty', 'FieldPathProperty', 'OptionalProperty', 'Utf8StrProperty', 'AnsiStrProperty',
    'ClassProperty', 'MulticastInlineDelegateProperty', 'SoftClassProperty', 'VerseStringProperty',
    'VerseDynamicProperty', 'VerseFunctionProperty',
]
names = []
indexes = {}


def name_index(name):
    if not name:
        return -1
    if name not in indexes:
        indexes[name] = len(names)
        names.append(name)
    return indexes[name]


def collect_type(prop):
    for key in ('structType', 'enumName'):
        name_index(prop.get(key))
    for key in ('innerType', 'valueType'):
        if key in prop:
            collect_type(prop[key])


for enum_name, values in mapping['enums'].items():
    name_index(enum_name)
    for value in values.values():
        name_index(value)
for schema in mapping['schemas']:
    name_index(schema['name'])
    name_index(schema['superType'])
    for prop in schema['properties']:
        name_index(prop['name'])
        collect_type(prop['mappingType'])

payload = bytearray()


def pack(format_string, *values):
    payload.extend(struct.pack('<' + format_string, *values))


def write_type(prop):
    type_name = prop['type']
    if type_name == 'MulticastSparseDelegateProperty':
        type_name = 'MulticastDelegateProperty'
    pack('B', type_names.index(type_name))
    if type_name == 'StructProperty':
        pack('i', name_index(prop['structType']))
    elif type_name == 'EnumProperty':
        write_type(prop['innerType'])
        pack('i', name_index(prop['enumName']))
    elif type_name in ('ArrayProperty', 'SetProperty', 'OptionalProperty'):
        write_type(prop['innerType'])
    elif type_name == 'MapProperty':
        write_type(prop['innerType'])
        write_type(prop['valueType'])


pack('I', len(names))
for name in names:
    encoded = name.encode('utf-8')
    pack('H', len(encoded))
    payload.extend(encoded)
pack('I', len(mapping['enums']))
for name, values in mapping['enums'].items():
    pack('iH', name_index(name), len(values))
    for value, member in values.items():
        pack('Qi', int(value) & 0xFFFFFFFFFFFFFFFF, name_index(member))
pack('I', len(mapping['schemas']))
for schema in mapping['schemas']:
    pack('iiHH', name_index(schema['name']), name_index(schema['superType']),
         schema['propertyCount'], len(schema['properties']))
    for prop in schema['properties']:
        pack('HBi', prop['index'], prop['arraySize'], name_index(prop['name']))
        write_type(prop['mappingType'])
header = struct.pack('<HBiBII', 0x30C4, 4, 0, 0, len(payload), len(payload))
target = ROOT / 'GuaMayCry_pdb_recovered.usmap'
target.write_bytes(header + payload)
print(f'{target}: {len(header) + len(payload)} bytes, {len(mapping["schemas"])} schemas')
