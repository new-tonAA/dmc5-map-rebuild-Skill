import hashlib
import importlib
import io
import json
import math
import sys
import types
from pathlib import Path

from workflow_config import settings, work_root

CONFIG = settings()
ROOT = work_root('chain_work')
PACKAGE = Path(CONFIG['reader_modules'])
namespace = types.ModuleType('chain_reader')
namespace.__path__ = [str(PACKAGE)]
sys.modules['chain_reader'] = namespace
reader = importlib.import_module('chain_reader.file_re_chain')


class CheckedStream(io.BytesIO):
    def read(self, size=-1):
        start = self.tell()
        value = super().read(size)
        if size >= 0 and len(value) != size:
            raise ValueError(f'Read outside chain file: {start} + {size}')
        return value

    def seek(self, offset, whence=0):
        result = super().seek(offset, whence)
        if not 0 <= result <= len(self.getbuffer()):
            raise ValueError(f'Seek outside chain file: {result}')
        return result


def plain(value):
    if hasattr(value, '__dict__'):
        return {key: plain(item) for key, item in vars(value).items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Nonfinite chain parameter')
    return value


sources = {
    'body': Path(CONFIG['source_body_chain']),
    'hair': Path(CONFIG['source_hair_chain']),
}
reports = []
for label, path in sources.items():
    data = path.read_bytes()
    chain = reader.ChainFile()
    chain.read(CheckedStream(data))
    if chain.Header.version != 21 or chain.Header.masterSize not in (0, len(data)):
        raise ValueError('Unexpected chain header version or size')
    sizes = chain.sizeData
    ranges = [(0, sizes.HEADER_SIZE, 'header')]
    tables = ((chain.Header.chainSettingsOffset, chain.ChainSettingsList, sizes.CHAIN_SETTING_SIZE, 'settings'),
              (chain.Header.chainModelCollisionOffset, chain.ChainCollisionList, sizes.COLLISION_SIZE, 'collision'),
              (chain.Header.chainGroupOffset, chain.ChainGroupList, sizes.CHAIN_GROUP_SIZE, 'group'),
              (chain.Header.chainWindSettingsOffset, chain.WindSettingsList, sizes.WIND_SIZE, 'wind'),
              (chain.Header.chainLinkOffset, chain.ChainLinkList, sizes.CHAIN_LINK_SIZE, 'link'))
    rewritten = io.BytesIO(data)
    chain.Header.write(rewritten)
    for offset, items, size, kind in tables:
        for index, item in enumerate(items):
            start = offset + index * size
            if start < sizes.HEADER_SIZE or start + size > len(data):
                raise ValueError('Invalid table range')
            ranges.append((start, start + size, kind + str(index)))
            rewritten.seek(start)
            item.write(rewritten)
            if rewritten.tell() != start + size:
                raise ValueError(f'{kind} record size mismatch: {rewritten.tell() - start} != {size}')
    for group_index, group in enumerate(chain.ChainGroupList):
        if group.settingID not in {setting.id for setting in chain.ChainSettingsList}:
            raise ValueError('Unknown group setting ID')
        for index, node in enumerate(group.nodeList):
            start = group.nodeOffset + index * sizes.NODE_SIZE
            ranges.append((start, start + sizes.NODE_SIZE, f'node{group_index}_{index}'))
            rewritten.seek(start)
            node.write(rewritten)
            if rewritten.tell() != start + sizes.NODE_SIZE:
                raise ValueError('Node size mismatch')
    for link_index, link in enumerate(chain.ChainLinkList):
        for node_index, node in enumerate(link.nodeColLinkList):
            start = link.nodeOffset + node_index * sizes.CHAIN_LINK_NODE_SIZE
            ranges.append((start, start + sizes.CHAIN_LINK_NODE_SIZE, f'linknode{link_index}_{node_index}'))
            rewritten.seek(start)
            node.write(rewritten)
            if rewritten.tell() != start + sizes.CHAIN_LINK_NODE_SIZE:
                raise ValueError('Link collision node size mismatch')
    ordered = sorted(ranges)
    if any(left[1] > right[0] for left, right in zip(ordered, ordered[1:])):
        raise ValueError('Overlapping structure ranges')
    rebuilt = rewritten.getvalue()
    if len(rebuilt) != len(data):
        raise ValueError('Field roundtrip changed file size')
    differences = [index for index, (first, second) in enumerate(zip(data, rebuilt)) if first != second]
    if differences:
        raise ValueError('Field decode/reencode differs at: ' + str(differences[:20]))
    payload = plain(chain)
    payload['source'] = str(path)
    payload['sha256'] = hashlib.sha256(data).hexdigest()
    payload['parserCommit'] = '54ed5d41a6360511b4b314c80e9b459032b32688'
    payload['validation'] = {'size': len(data), 'decodedRecords': len(ranges), 'roundtripIdentical': True,
                             'structureRanges': ordered, 'unparsedPaddingAndStringsPreserved': True}
    (ROOT / (label + '_chain.json')).write_text(json.dumps(payload, indent=2), encoding='utf-8')
    summary = {'part': label, 'groups': len(chain.ChainGroupList), 'nodes': sum(group.nodeCount for group in chain.ChainGroupList),
               'settings': len(chain.ChainSettingsList), 'collisions': len(chain.ChainCollisionList),
               'winds': len(chain.WindSettingsList), 'roundtripIdentical': True}
    reports.append(summary)
    print(summary)
    for group in chain.ChainGroupList:
        print('GROUP', group.terminateNodeName, group.nodeCount, group.settingID, group.attrFlags,
              [(node.angleMode, node.angleLimitRad, node.collisionRadius, node.attrFlags, node.attachType) for node in group.nodeList])
    print('SETTINGS', [plain(setting) for setting in chain.ChainSettingsList])
    print('COLLISIONS', [(collision.jointNameHash, collision.pairJointNameHash, collision.radius,
                           collision.chainCollisionShape, collision.posX, collision.posY, collision.posZ) for collision in chain.ChainCollisionList])
(ROOT / 'chain_parse_validation.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')
