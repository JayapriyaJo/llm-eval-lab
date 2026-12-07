"""Root pytest config. Command-line options must be registered here, at the top
level, so pytest knows them before it starts collecting tests."""


def pytest_addoption(parser):
    parser.addoption("--limit", type=int, default=None,
                     help="evals: only the first N questions of each group (cheap trial run)")
    parser.addoption("--tag", default=None,
                     help="evals: label added to the results file name, e.g. --tag before")
