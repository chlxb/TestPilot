from .cli.main import main as dispatch
from .core.config import ENGINE_ROOT as ROOT


def main(argv=None):
    return dispatch(argv, engine_root=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
