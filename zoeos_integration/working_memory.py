"""Owner-managed, session-only attention bookmarks; no task execution authority."""
import re
import time

TTL = 86400
MAX_TOPICS = 8
IDENTIFIER = re.compile(r'[a-z][a-z0-9_-]{0,31}')
CONTINUATION = re.compile(r'(?:next|continue|carry on|go on|resume)[.!?]*', re.I)
HELP = ('Use /memory focus start ID TITLE, /memory focus note CHECKPOINT, '
        '/memory focus resume ID, /memory focus pause, /memory focus list, '
        '/memory focus forget ID CONFIRM, or /memory focus clear CONFIRM.')


def _text(value, safe):
    return (isinstance(value, str) and 0 < len(value) <= 240 and value == value.strip()
            and not any(ord(c) < 32 for c in value) and safe(value))


def validated_context(value, safe):
    """Copy only known bounded fields for historical model context."""
    if not isinstance(value, dict) or set(value) != {'id', 'title', 'checkpoint'}:
        return None
    if not isinstance(value['id'], str) or not IDENTIFIER.fullmatch(value['id']):
        return None
    if not _text(value['title'], safe) or not (value['checkpoint'] == '' or _text(value['checkpoint'], safe)):
        return None
    return dict(value)


class WorkingMemory:
    # Runtime owns the lock around this session-local object.
    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self.topics = {}
        self.selected = None

    def clear(self):
        self.topics.clear()
        self.selected = None

    def _prune(self, now):
        self.topics = {k: v for k, v in self.topics.items() if v['expires'] > now}
        if self.selected not in self.topics:
            self.selected = None

    def context(self, query):
        self._prune(self.clock())
        if not isinstance(query, str) or not CONTINUATION.fullmatch(query.strip()) or self.selected is None:
            return None
        row = self.topics[self.selected]
        return {'id': self.selected, 'title': row['title'], 'checkpoint': row['checkpoint']}

    def command(self, argument, safe):
        now = self.clock()
        self._prune(now)
        parts = argument.split(maxsplit=1)
        action = parts[0].lower() if parts else 'list'
        arg = parts[1].strip() if len(parts) == 2 else ''
        if action == 'list' and not arg:
            return '\n'.join(f"{key} [{'active' if key == self.selected else 'paused'}] {r['title']}"
                             + (' — checkpoint: '+r['checkpoint'] if r['checkpoint'] else '')
                             for key,r in self.topics.items()) or 'No active working-memory bookmarks.'
        if action == 'start':
            fields = arg.split(maxsplit=1)
            if len(fields) != 2 or not IDENTIFIER.fullmatch(fields[0]) or not _text(fields[1],safe):
                raise ValueError('invalid_focus_title_or_id')
            key,title = fields
            if key in self.topics or len(self.topics) >= MAX_TOPICS:
                raise ValueError('focus_exists_or_capacity_reached')
            self.topics[key] = {'title': title, 'checkpoint': '', 'expires': now+TTL}
            self.selected = key
        elif action == 'note':
            if self.selected is None or not _text(arg,safe):
                raise ValueError('active_focus_and_valid_checkpoint_required')
            self.topics[self.selected].update(checkpoint=arg,expires=now+TTL)
        elif action == 'resume':
            if arg not in self.topics:
                raise ValueError('unknown_focus')
            self.selected = arg
            self.topics[arg]['expires'] = now+TTL
        elif action == 'pause' and not arg:
            self.selected = None
            return 'Working focus paused. Existing bookmarks retained until expiry.'
        elif action == 'forget':
            fields = arg.split()
            if len(fields)!=2 or fields[1]!='CONFIRM' or fields[0] not in self.topics:
                raise ValueError('unknown_focus_or_confirmation_required')
            del self.topics[fields[0]]
            if self.selected == fields[0]:
                self.selected = None
            return 'Working-memory bookmark removed.'
        elif action == 'clear' and arg == 'CONFIRM':
            self.clear()
            return 'Working-memory bookmarks cleared.'
        else:
            raise ValueError('invalid_focus_command')
        row=self.topics[self.selected]
        return f"Active focus: {self.selected} — {row['title']}" + ('; checkpoint: '+row['checkpoint'] if row['checkpoint'] else '') + '. Bookmark only; no task executed.'
