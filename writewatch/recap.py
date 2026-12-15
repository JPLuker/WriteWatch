"""Weekly recap (#10) built only from stored aggregate session statistics.

No document names, paths or content are inputs. Values a week cannot support
are omitted rather than estimated, matching metrics.rows().
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

MODES = ('Writing', 'Revision')


def session_day(session) -> date:
    return datetime.fromisoformat(session.started).astimezone().date()


@dataclass
class DayTotal:
    day: date
    sessions: int = 0
    seconds: float = 0
    net: int = 0


@dataclass
class WeeklyRecap:
    start: date
    end: date
    days: list = field(default_factory=list)
    sessions: int = 0
    completed: int = 0
    interrupted: int = 0
    seconds: float = 0
    net: int = 0
    added: int | None = None
    removed: int | None = None
    goals_set: int = 0
    goals_reached: int = 0
    longest_seconds: float = 0
    previous_sessions: int = 0
    previous_seconds: float = 0
    previous_net: int = 0
    streak: int = 0
    show: frozenset = frozenset()

    @property
    def active_days(self):
        return sum(1 for d in self.days if d.sessions)

    @property
    def chart_key(self):
        """Bars use minutes when time is shown, otherwise net words, otherwise sessions."""
        return 'time' if 'time' in self.show else 'net' if 'net' in self.show else 'sessions'

    def day_value(self, day: DayTotal):
        key = self.chart_key
        return day.seconds / 60 if key == 'time' else day.net if key == 'net' else day.sessions

    @property
    def best_day(self):
        active = [d for d in self.days if d.sessions]
        if not active:
            return None
        # Ties go to the later day, the one the writer most likely remembers.
        return max(reversed(active), key=self.day_value)

    def day_label(self, day: DayTotal):
        key = self.chart_key
        if key == 'time':
            return duration(day.seconds)
        if key == 'net':
            return f'{day.net:+,} net words'
        return f'{day.sessions} session' + ('' if day.sessions == 1 else 's')

    def rows(self):
        """(title, value) pairs in a fixed order; missing data is left out."""
        if not self.sessions:
            return []
        result = [('Sessions', f'{self.sessions} on {self.active_days} day' + ('' if self.active_days == 1 else 's'))]
        if 'time' in self.show:
            result.append(('Session time', duration(self.seconds)))
        if 'net' in self.show:
            result.append(('Net words', f'{self.net:+,}'))
        if self.added is not None:
            result.append(('Words added', f'{self.added:,}'))
        if self.removed is not None:
            result.append(('Words removed', f'{self.removed:,}'))
        if 'goal' in self.show and self.goals_set:
            result.append(('Goals reached', f'{self.goals_reached} of {self.goals_set}'))
        best = self.best_day
        if best is not None and self.active_days > 1:
            result.append(('Best day', f'{best.day.strftime("%A")} · {self.day_label(best)}'))
        if 'time' in self.show and self.longest_seconds:
            result.append(('Longest session', duration(self.longest_seconds)))
        compare = []
        if 'time' in self.show:
            compare.append(signed_duration(self.seconds - self.previous_seconds))
        if 'net' in self.show:
            compare.append(f'{self.net - self.previous_net:+,} net words')
        if not compare:
            compare.append(f'{self.sessions - self.previous_sessions:+} sessions')
        result.append(('Vs. previous 7 days', ' · '.join(compare)))
        if self.streak:
            result.append(('Streak', f'{self.streak} day' + ('' if self.streak == 1 else 's')))
        return result

    @property
    def date_range(self):
        def short(d):
            return f'{d:%b} {d.day}'
        if self.start.year == self.end.year:
            return f'{short(self.start)} – {short(self.end)}, {self.end.year}'
        return f'{short(self.start)}, {self.start.year} – {short(self.end)}, {self.end.year}'

    def summary(self):
        lines = ['WriteWatch · My week', self.date_range]
        rows = self.rows()
        if not rows:
            lines.append('No sessions in these 7 days')
        lines += [f'{title}: {value}' for title, value in rows]
        return '\n'.join(lines + ['#WriteWatch'])


def duration(seconds):
    minutes = int(seconds) // 60
    hours, minutes = divmod(minutes, 60)
    return f'{hours}h {minutes:02d}m' if hours else f'{minutes}m'


def signed_duration(seconds):
    sign = '-' if seconds < 0 else '+'
    return sign + duration(abs(seconds))


def streak(sessions, today):
    """Consecutive days with a completed session, ending today or yesterday."""
    days = {session_day(s) for s in sessions if s.status == 'done'}
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


def shown_metrics(enabled):
    """A week mixes modes, so an aggregate is shown only when every mode shows it."""
    return frozenset(key for key in ('time', 'net', 'added', 'removed', 'goal')
                     if all(key in enabled(mode) for mode in MODES))


def weekly(sessions, today: date, enabled=None):
    """Recap of the 7 days ending today (inclusive), compared with the 7 days before.

    sessions: completed and interrupted sessions from Store.history().
    enabled: callable mode -> enabled metric keys; defaults to every metric.
    """
    show = shown_metrics(enabled) if enabled else frozenset({'time', 'net', 'added', 'removed', 'goal'})
    start = today - timedelta(days=6)
    recap = WeeklyRecap(start, today, [DayTotal(start + timedelta(days=i)) for i in range(7)],
                        streak=streak(sessions, today), show=show)
    week, previous = [], []
    for session in sessions:
        if session.status not in ('done', 'interrupted'):
            continue
        day = session_day(session)
        if start <= day <= today:
            week.append(session)
        elif start - timedelta(days=7) <= day < start:
            previous.append(session)
    for session in week:
        total = recap.days[(session_day(session) - start).days]
        total.sessions += 1
        total.seconds += session.seconds
        total.net += session.net
        recap.sessions += 1
        recap.completed += session.status == 'done'
        recap.interrupted += session.status == 'interrupted'
        recap.seconds += session.seconds
        recap.net += session.net
        recap.longest_seconds = max(recap.longest_seconds, session.seconds)
        if session.goal:
            recap.goals_set += 1
            recap.goals_reached += session.progress >= 1
    # Sessions saved before 0.8.0 have no addition/removal counts; never undercount.
    if week and all(s.revision_metrics for s in week):
        if 'added' in show:
            recap.added = sum(s.added for s in week)
        if 'removed' in show:
            recap.removed = sum(s.removed for s in week)
    recap.previous_sessions = len(previous)
    recap.previous_seconds = sum(s.seconds for s in previous)
    recap.previous_net = sum(s.net for s in previous)
    return recap
