import array
import ast
import struct
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


def _parse_po(po_path: Path) -> dict[str, str]:
    messages: dict[str, str] = {}
    msgid_parts: list[str] = []
    msgstr_parts: list[str] = []
    state = None

    def flush():
        nonlocal msgid_parts, msgstr_parts
        if msgid_parts or msgstr_parts:
            key = ''.join(msgid_parts)
            val = ''.join(msgstr_parts)
            if key == '' or val != '':
                messages[key] = val
        msgid_parts = []
        msgstr_parts = []

    for raw_line in po_path.read_text(encoding='utf-8').splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('msgid '):
            flush()
            state = 'msgid'
            msgid_parts.append(ast.literal_eval(line[6:].strip()))
        elif line.startswith('msgstr '):
            state = 'msgstr'
            msgstr_parts.append(ast.literal_eval(line[7:].strip()))
        elif line.startswith('"') and state == 'msgid':
            msgid_parts.append(ast.literal_eval(line))
        elif line.startswith('"') and state == 'msgstr':
            msgstr_parts.append(ast.literal_eval(line))

    flush()
    return messages


def _write_mo(messages: dict[str, str], mo_path: Path) -> None:
    keys = sorted(messages.keys())
    offsets = []
    ids = b''
    strs = b''

    for key in keys:
        encoded_id = key.encode('utf-8')
        encoded_str = messages[key].encode('utf-8')
        offsets.append((len(ids), len(encoded_id), len(strs), len(encoded_str)))
        ids += encoded_id + b'\x00'
        strs += encoded_str + b'\x00'

    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)

    koffsets = []
    voffsets = []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]

    output = struct.pack(
        'Iiiiiii',
        0x950412DE,
        0,
        len(keys),
        7 * 4,
        7 * 4 + len(keys) * 8,
        0,
        0,
    )
    output += array.array('i', koffsets).tobytes()
    output += array.array('i', voffsets).tobytes()
    output += ids
    output += strs

    mo_path.write_bytes(output)


class Command(BaseCommand):
    help = "locale papkasidagi barcha .po tarjima fayllarini .mo formatiga kompilyatsiya qiladi."

    def handle(self, *args, **options):
        compiled = 0
        for locale_dir in getattr(settings, 'LOCALE_PATHS', []):
            for po_path in Path(locale_dir).rglob('*.po'):
                mo_path = po_path.with_suffix('.mo')
                messages = _parse_po(po_path)
                _write_mo(messages, mo_path)
                compiled += 1
                self.stdout.write(f'Compiled: {po_path} -> {mo_path}')

        self.stdout.write(self.style.SUCCESS(f'{compiled} ta tarjima fayli kompilyatsiya qilindi.'))
