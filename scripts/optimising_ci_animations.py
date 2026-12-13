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
    assert execution > 0
    capacity = 60 / execution
    assert 0 <= arrivals < capacity
    return 60 * arrivals / (2 * capacity * (capacity - arrivals))


class QueueingCliff(Scene):
    def construct(self) -> None:
        self.camera.background_color = "#111111"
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
        self.play(Write(title), Create(axes), FadeIn(xlabel), FadeIn(ylabel))

        def curve(execution: float, color: str):
            capacity = 60 / execution
            # Stop at the top of the visible plot, not at the singularity.
            limit = 2 * capacity**2 / (1 + 2 * capacity)
            assert 0 < limit < capacity
            assert abs(waiting_minutes(limit, execution) - 60) < 1e-8
            return axes.plot(
                lambda x: waiting_minutes(x, execution), x_range=[0, limit, 0.015], color=color
            )

        def capacity_line(execution: float, color: str):
            capacity = 60 / execution
            return DashedLine(
                axes.c2p(capacity, 0), axes.c2p(capacity, 60), color=color, stroke_opacity=0.5
            )

        original = curve(10, RED)
        original_limit = capacity_line(10, RED)
        legend = Text("10-minute pipeline", color=RED, font_size=23).to_edge(RIGHT).shift(UP * 1.5)
        self.play(Create(original), Create(original_limit), FadeIn(legend), run_time=3)
        arrival = ValueTracker(3.0)
        dot = always_redraw(
            lambda: Dot(
                axes.c2p(arrival.get_value(), waiting_minutes(arrival.get_value(), 10)),
                color=RED,
            )
        )
        label = always_redraw(
            lambda: Text(
                f"{arrival.get_value():.1f}/hr: {waiting_minutes(arrival.get_value(), 10):.1f} min",
                font_size=22,
            ).next_to(dot, LEFT, buff=0.15)
        )
        self.play(FadeIn(dot), FadeIn(label))
        self.wait(0.8)
        for rate in (4.0, 5.0, 5.5):
            self.play(arrival.animate.set_value(rate), run_time=1.8, rate_func=linear)
            self.wait(0.8)
        self.play(FadeOut(dot), FadeOut(label))
        self.wait(0.5)
        improved = curve(8, GREEN)
        improved_limit = capacity_line(8, GREEN)
        improved_legend = Text("8-minute pipeline", color=GREEN, font_size=23).next_to(
            legend, DOWN, aligned_edge=LEFT
        )
        self.play(Create(improved), Create(improved_limit), FadeIn(improved_legend), run_time=3)
        rate = 5.0
        before = waiting_minutes(rate, 10) + 10
        after = waiting_minutes(rate, 8) + 8
        reduction = 100 * (1 - after / before)
        assert abs(before - 35) < 1e-8
        assert abs(after - 16) < 1e-8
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
        self.play(FadeIn(dots), FadeIn(summary))
        self.wait(4)


PI_OVER_TWO = 1.5707963267948966


if __name__ == "__main__":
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
        QueueingCliff().render()
    assert output.is_file(), f"Missing video: {output}"
    assert output.stat().st_size > 0, "Video is empty"
    print(f"Rendered: {output}")
