"""three-cheeser: deterministic Three.js explainer videos, from interview to MP4.

    from three_cheeser import ThreejsRender          # render a project folder to MP4
    from three_cheeser import LocalLLM, VideoAgent   # interview + code generation with a local model

Command line: `three-cheeser render PROJECT [-o OUTPUT]`, `three-cheeser check`, `three-cheeser create`.
"""
__version__ = "0.1.0"

__all__ = ["ThreejsRender", "StaticServer", "LocalLLM", "VideoAgent", "__version__"]


def __getattr__(name):            # lazy imports: the LLM part works without Playwright and vice versa
    if name == "ThreejsRender":
        from .renderer import ThreejsRender
        return ThreejsRender
    if name == "StaticServer":
        from .server import StaticServer
        return StaticServer
    if name == "LocalLLM":
        from .llm import LocalLLM
        return LocalLLM
    if name == "VideoAgent":
        from .agent import VideoAgent
        return VideoAgent
    raise AttributeError(name)
