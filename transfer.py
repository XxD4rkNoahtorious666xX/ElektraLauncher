"""Live transfer state. Manager callback remains unchanged."""
from dataclasses import dataclass, field
import re

SPEED = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*MB/s")

@dataclass
class Transfer:
    name: str
    short: str
    version: str
    size: int
    label: str = "Forbereder …"
    fraction: float | None = 0.0
    received: int = 0
    speed: float | None = None
    samples: list = field(default_factory=list)
    downloaded: bool = False

    def progress(self, fraction, label):
        self.label = label
        self.fraction = None if fraction is None else min(1., max(0., float(fraction)))
        match = SPEED.search(label)
        if match and self.fraction is not None:
            self.received = round(self.size * self.fraction)
            self.speed = float(match.group(1))
            self.samples.append(self.speed)
            self.samples[:] = self.samples[-180:]
        else:
            self.speed = None
        if "verifisert" in label.lower():
            self.downloaded = True
            self.received = self.size
        elif self.received >= self.size > 0:
            self.downloaded = True

    def eta(self):
        if not self.speed or self.downloaded:
            return None
        return max(0, (self.size-self.received)/1024**2/self.speed)

def size_text(n):
    return f"{n/1024**2:.1f} MB"
