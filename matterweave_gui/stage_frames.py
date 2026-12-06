"""A unique-step playback copy; complete stage-boundary source frames remain."""

from .trajectory import _read


class BoundaryFrames:
    def __init__(self, source, target):
        self.source = source
        self.output = target.open('xb')
        self.offset = 0
        self.pending = None

    def poll(self, final=False, strict=True):
        if not self.source.exists():
            return
        with self.source.open('rb') as stream:
            stream.seek(self.offset)
            while stream.peek(1):
                start = stream.tell()
                try:
                    frame = _read(stream, False, 10000)
                except ValueError as error:
                    if 'incomplete frame' in str(error) and (not final or not strict):
                        break
                    raise
                end = stream.tell()
                stream.seek(start)
                raw = stream.read(end-start)
                if self.pending and frame.step < self.pending[0]:
                    raise ValueError('Stage trajectory step numbers decreased')
                if self.pending and frame.step != self.pending[0]:
                    self.output.write(self.pending[1])
                    self.output.flush()
                self.pending = (frame.step, raw)
                self.offset = end
        if final and self.pending:
            self.output.write(self.pending[1])
            self.output.flush()
            self.pending = None

    def close(self):
        self.output.close()
