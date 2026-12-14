# /// script
# requires-python = ">=3.13"
# dependencies = ["manim==0.22.1"]
# ///

from manim import (
    DOWN,
    GREEN,
    LEFT,
    RED,
    RIGHT,
    UP,
    Axes,
    Create,
    DashedLine,
    Dot,
    FadeIn,
    FadeOut,
    Scene,
    Text,
    ValueTracker,
    VGroup,
    Write,
    always_redraw,
    linear,
)


def waiting_minutes(arrivals: float, execution: float) -> float:
    assert execution > 0, f"a pipeline takes some time to run, got execution={execution!r}"
    capacity = 60 / execution
    assert 0 <= arrivals < capacity, (
        f"the queue only settles below capacity {capacity}, got arrivals={arrivals!r}"
    )
    return 60 * arrivals / (2 * capacity * (capacity - arrivals))


def curve(axes: Axes, execution: float, color: str):
    assert axes is not None, "Axes must exist before plotting a curve"
    capacity = 60 / execution
    limit = 2 * capacity**2 / (1 + 2 * capacity)
    assert 0 < limit < capacity, (
        f"the hour-long wait falls below capacity {capacity}, got limit={limit!r}"
    )
    assert abs(waiting_minutes(limit, execution) - 60) < 1e-8, (
        f"at limit={limit!r} the wait should be 60 minutes"
    )
    return axes.plot(
        lambda x: waiting_minutes(x, execution), x_range=[0, limit, 0.015], color=color
    )


def capacity_line(axes: Axes, execution: float, color: str) -> DashedLine:
    assert axes is not None, "Axes must exist before drawing a capacity line"
    assert execution > 0, f"Execution time must be positive, got {execution}"
    capacity = 60 / execution
    return DashedLine(
        axes.c2p(capacity, 0), axes.c2p(capacity, 60), color=color, stroke_opacity=0.5
    )


def arrival_marker(axes: Axes, arrival: ValueTracker) -> VGroup:
    assert axes is not None, "Axes must exist before placing a marker"
    assert arrival is not None, "Arrival tracker must exist before placing a marker"
    rate = arrival.get_value()
    wait = waiting_minutes(rate, 10)
    dot = Dot(axes.c2p(rate, wait), color=RED)
    label = Text(f"{rate:.1f}/hr: {wait:.1f} min", font_size=22).next_to(dot, LEFT, buff=0.15)
    return VGroup(dot, label)


def draw_queueing_cliff(scene: Scene) -> None:
    assert scene is not None, "A scene is needed to draw the animation into"
    assert scene.camera is not None, "Scene camera must be initialised"
    scene.camera.background_color = "#111111"
    title = Text("The queueing cliff", font_size=42).to_edge(UP)
    axes = Axes(
        x_range=[0, 8, 1],
        y_range=[0, 60, 10],
        x_length=8.5,
        y_length=4.5,
        tips=False,
        axis_config={"include_numbers": True, "font_size": 22},
    ).shift(LEFT * 1.4 + DOWN * 0.35)
    xlabel = Text("Pushes or merges per hour", font_size=23).next_to(axes, DOWN, buff=0.35)
    ylabel = (
        Text("Waiting time (minutes)", font_size=23)
        .rotate(PI_OVER_TWO)
        .next_to(axes, LEFT, buff=0.25)
    )
    scene.play(Write(title), Create(axes), FadeIn(xlabel), FadeIn(ylabel))
    legend = show_cliff(scene, axes)
    show_improvement(scene, axes, legend)


def show_cliff(scene: Scene, axes: Axes) -> Text:
    assert axes is not None, "Axes must exist before showing the cliff"
    assert scene.camera is not None, "Scene camera must be initialised"
    original = curve(axes, 10, RED)
    original_limit = capacity_line(axes, 10, RED)
    legend = Text("10-minute pipeline", color=RED, font_size=23).to_edge(RIGHT).shift(UP * 1.5)
    scene.play(Create(original), Create(original_limit), FadeIn(legend), run_time=3)
    arrival = ValueTracker(3.0)
    marker = always_redraw(lambda: arrival_marker(axes, arrival))
    scene.play(FadeIn(marker))
    scene.wait(0.8)
    for rate in (4.0, 5.0, 5.5):
        scene.play(arrival.animate.set_value(rate), run_time=1.8, rate_func=linear)
        scene.wait(0.8)
    scene.play(FadeOut(marker))
    scene.wait(0.5)
    return legend


def show_improvement(scene: Scene, axes: Axes, legend: Text) -> None:
    assert axes is not None, "Axes must exist before showing the improvement"
    assert legend is not None, "Original legend is needed to anchor the new one"
    improved = curve(axes, 8, GREEN)
    improved_limit = capacity_line(axes, 8, GREEN)
    improved_legend = Text("8-minute pipeline", color=GREEN, font_size=23).next_to(
        legend, DOWN, aligned_edge=LEFT
    )
    scene.play(Create(improved), Create(improved_limit), FadeIn(improved_legend), run_time=3)
    rate = 5.0
    before = waiting_minutes(rate, 10) + 10
    after = waiting_minutes(rate, 8) + 8
    reduction = 100 * (1 - after / before)
    assert abs(before - 35) < 1e-8, (
        f"the article says 35 minutes before, the model gives {before!r}"
    )
    assert abs(after - 16) < 1e-8, f"the article says 16 minutes after, the model gives {after!r}"
    dots = VGroup(
        Dot(axes.c2p(rate, before - 10), color=RED), Dot(axes.c2p(rate, after - 8), color=GREEN)
    )
    summary = (
        VGroup(
            Text("At 5 pushes or merges/hr", font_size=18),
            Text(f"{before:g} min → {after:g} min", font_size=24),
            Text(f"{reduction:.0f}% less feedback time", font_size=22, color=GREEN),
        )
        .arrange(DOWN, aligned_edge=LEFT, buff=0.2)
        .next_to(improved_legend, DOWN, aligned_edge=LEFT, buff=0.5)
    )
    scene.play(FadeIn(dots), FadeIn(summary))
    scene.wait(4)


PI_OVER_TWO = 1.5707963267948966


if __name__ == "__main__":
    from functools import partial
    from pathlib import Path

    from manim import tempconfig

    output = Path.cwd() / "queueing-cliff.mp4"
    with tempconfig(
        {
            "quality": "high_quality",
            "output_file": str(output),
            "write_to_movie": True,
            "format": "mp4",
            "disable_caching": True,
        }
    ):
        scene = Scene()
        scene.construct = partial(draw_queueing_cliff, scene)
        scene.render()
    assert output.is_file(), f"Missing video: {output}"
    size = output.stat().st_size
    assert size > 0, f"Video {output} is {size} bytes, expected a non-empty file"
    print(f"Rendered: {output}")
