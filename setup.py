"""Bundle the checkout's reference spectrum without maintaining a second copy."""
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


REFERENCE_SPECTRUM = Path('data/wien2k_ni/Ni_fm.xmcd')


class BuildPy(build_py):
    @property
    def reference_output(self):
        return Path(self.build_lib) / 'emcd_sim' / REFERENCE_SPECTRUM

    def run(self):
        super().run()
        if not self.editable_mode:
            target = self.reference_output
            self.mkpath(str(target.parent))
            self.copy_file(str(Path(__file__).parent / REFERENCE_SPECTRUM), str(target))

    def get_outputs(self, include_bytecode=1):
        outputs = super().get_outputs(include_bytecode)
        return outputs if self.editable_mode else [*outputs, str(self.reference_output)]


setup(cmdclass={'build_py': BuildPy})
