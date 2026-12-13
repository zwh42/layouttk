using System.IO;

namespace Layouttk;

public partial class MainWindow
{
    private async Task SmokeDrawing()
    {
        LoadDocument("", await engine.New());
        var view = Canvas.Snapshot;
        GridStep.Text = "50";
        if (Canvas.Snap(view.Screen(new(-76, 71))) != new World(-100, 50))
            throw new InvalidDataException("Signed grid snapping failed.");
        await Draw("rectangle", [[-2000, -1000], [1000, 1000]]);
        await Draw("polygon", [[0, 0], [2000, 0], [2000, 2000], [0, 2000]]);
        if (!Pending || !UndoButton.IsEnabled || layers.Length != 1 || Canvas.Snapshot != view)
            throw new InvalidDataException("New geometry lost camera, history or layer inventory.");
        Canvas.Present(await Request(view), view);
        Canvas.Pick(view.Screen(new(1500, 1500)));
        Canvas.Pick(view.Screen(new(500, 500)), extend: true);
        if (!BooleanActions.IsEnabled || EditableSelection() is not [1, 0])
            throw new InvalidDataException("Could not select B below A.");
        await SmokeDrag(view);
        SetLayer([10, 2]);
        await Draw("path", [[-500, -2000], [2200, -2000]]);
        if (layers.Length != 2 || !layers.Any(l => l.Pair is [10, 2] && l.Shown))
            throw new InvalidDataException("New layer missing.");
        await Edit("Undoing…", engine.Undo);
        if (layers.Length != 1) throw new InvalidDataException("Stale layer after undo.");
        await DrawingSmoke.Run(engine);
    }

    private async Task SmokeDrag(View view)
    {
        var start = view.Screen(new(-974, -320)); // Inside B, outside A, deliberately off grid.
        var end = view.Screen(new(-698, -439));
        var before = document!.Revision;
        Canvas.BeginGesture(start, false);
        Canvas.MoveGesture(end);
        SetTool(Mode.Select); // Same cancellation path as Escape.
        if (Canvas.EndGesture(end, false) != null || Canvas.Snapshot != view)
            throw new InvalidDataException("Cancelling a selection drag changed the view or emitted a move.");

        Canvas.BeginGesture(view.Screen(new(-3500, 0)), false);
        if (Canvas.EndGesture(start, false) != null || Canvas.Snapshot == view)
            throw new InvalidDataException("Dragging blank space did not pan.");
        Canvas.Fit([-5000, -5000, 5000, 5000]);
        SetTool(Mode.Pan);
        Canvas.BeginGesture(start, false);
        if (Canvas.EndGesture(end, false) != null || Canvas.Snapshot == view)
            throw new InvalidDataException("Pan mode moved a shape or failed to pan.");
        Canvas.Fit([-5000, -5000, 5000, 5000]);
        SetTool(Mode.Select);

        Canvas.BeginGesture(start, false);
        if (Canvas.EndGesture(start, false) != null) throw new InvalidDataException("Click emitted an edit.");
        Canvas.Pick(view.Screen(new(1500, 1500)), extend: true);
        Canvas.BeginGesture(start, true);
        if (Canvas.EndGesture(end, true) != null) throw new InvalidDataException("Shift-drag emitted an edit.");
        Canvas.Fit([-5000, -5000, 5000, 5000]);
        Canvas.BeginGesture(start, false);
        Canvas.MoveGesture(end);
        var offset = Canvas.EndGesture(end, false);
        if (offset != new World(300, -100) || Canvas.Snapshot != view)
            throw new InvalidDataException("Drag failed to snap the displacement or moved the camera.");
        await TranslateSelection(offset.Value);
        if ((await engine.Geometry("TOP", 0)).Points[0] is not [-1700, -1100] ||
            (await engine.Geometry("TOP", 1)).Points[0] is not [300, -100])
            throw new InvalidDataException("Dragging did not move both selected shapes.");
        await Edit("Undoing…", engine.Undo);
        if (document.Revision != before) throw new InvalidDataException("Drag did not undo in one step.");
    }
}
