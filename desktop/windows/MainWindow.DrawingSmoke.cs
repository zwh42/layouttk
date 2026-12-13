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
        await SmokeMarquee();
        await SmokeHandles();
        SmokeBrowser();
        await SmokeOverview();
        await Edit("Undoing…", engine.Undo);
        if (layers.Length != 1) throw new InvalidDataException("Stale layer after undo.");
        await Edit("Adding ring…", () => engine.RingPcell("TOP", [0, 0], new([1, 0], 5000, 500, 200, 16000)));
        string child = (await engine.Instance("TOP", 2)).Target;
        NavigateTo(child);
        if (active?.Name != child || !BackButton.IsEnabled) throw new InvalidDataException("Child navigation failed.");
        BackClicked(this, new System.Windows.RoutedEventArgs());
        if (active?.Name != "TOP") throw new InvalidDataException("Back did not return to parent.");
        await Edit("Undoing…", engine.Undo);
        if (cells.ContainsKey(child)) throw new InvalidDataException("Stale ring definition after undo.");
        await Edit("Redoing…", engine.Redo);
        NavigateTo(child);
        await Edit("Undoing…", engine.Undo);
        if (active?.Name != "TOP" || cells.ContainsKey(child))
            throw new InvalidDataException("An undone PCell left its missing definition active.");
        await CreateCell("PAD");
        if (active?.Name != "PAD" || !BackButton.IsEnabled || !cells.ContainsKey("TOP"))
            throw new InvalidDataException("New cell did not open as an independent definition.");
        await Edit("Undoing…", engine.Undo);
        if (active?.Name != "TOP" || cells.ContainsKey("PAD"))
            throw new InvalidDataException("Undo of a new cell did not restore TOP.");
        await DrawingSmoke.Run(engine);
    }

    private async Task SmokeHandles()
    {
        var view = Canvas.Snapshot;
        var start = view.Screen(new(2200, -2000));
        var end = view.Screen(new(1000, -1000));
        var mid = view.Screen(new(850, -2000));
        GridStep.Text = "127";
        if (!Canvas.SmartSnap || Canvas.Snap(mid) != new World(850, -2000) ||
            Canvas.Snap(mid, exclude: 2) == new World(850, -2000) ||
            Canvas.Snap(end, bypass: true) == new World(1000, -1000))
            throw new InvalidDataException("Midpoint, self-exclusion or grid bypass failed.");
        Canvas.Pick(mid);
        var stored = await engine.Geometry("TOP", 2);
        var before = document!.Revision;
        if (!Canvas.SetupHandles("TOP", 2, stored)) throw new InvalidDataException("Path handles unavailable.");
        Canvas.BeginGesture(start, false);
        Canvas.MoveGesture(end);
        SetTool(Mode.Select);
        Canvas.EndGesture(end, false);
        await handleCommit;
        if (Canvas.HasHandles || document.Revision != before)
            throw new InvalidDataException("Cancelling a vertex drag committed geometry.");

        if (!Canvas.SetupHandles("TOP", 2, stored)) throw new InvalidDataException("Could not reopen handles.");
        Canvas.BeginGesture(start, false);
        var near = end + new System.Windows.Vector(2, 1);
        Canvas.MoveGesture(near);
        Canvas.EndGesture(near, false);
        await handleCommit;
        if (await engine.Geometry("TOP", 2) is not { Points: [[-500, -2000], [1000, -1000]], Width: 100 })
            throw new InvalidDataException("Vertex drag lost the smart snap or path width.");
        if (!Canvas.HasHandles || EditableSelection() is not [2])
            throw new InvalidDataException("Dragging a vertex exited handle mode.");
        GridStep.Text = "50";

        // Use the midpoint of the just-edited segment without picking or entering handle mode again.
        var inserted = view.Screen(new(850, -2500));
        Canvas.BeginGesture(view.Screen(new(250, -1500)), false);
        Canvas.EndGesture(inserted, false);
        await handleCommit;
        var joint = await engine.Geometry("TOP", 2);
        if (joint.Points is not [_, [850, -2500], _])
            throw new InvalidDataException("Midpoint drag did not insert a new joint.");
        if (!Canvas.HasHandles || EditableSelection() is not [2])
            throw new InvalidDataException("Inserting a joint exited handle mode.");
        Canvas.BeginGesture(inserted, false);
        Canvas.EndGesture(inserted, false);
        if (!Canvas.DeleteHandle()) throw new InvalidDataException("Could not delete selected joint.");
        await handleCommit;
        if (!Canvas.HasHandles || EditableSelection() is not [2] ||
            (await engine.Geometry("TOP", 2)).Points is not [[-500, -2000], [1000, -1000]])
            throw new InvalidDataException("Vertex deletion lost the edited shape or its handles.");
        SetTool(Mode.Select);
        if (Canvas.HasHandles) throw new InvalidDataException("Escape did not finish editing.");
        await Edit("Undoing…", engine.Undo);
        await Edit("Undoing…", engine.Undo);
        await Edit("Undoing…", engine.Undo);
        if (document.Revision != before) throw new InvalidDataException("Expected one undo per vertex edit.");
    }

    private void SmokeBrowser()
    {
        CellSearch.Text = "top";
        if (CellMatches.Items.Count != 1) throw new InvalidDataException("Failed to match cell name.");
        CellSearch.Clear();
        LayerSearch.Text = "10/2";
        if (Layers.Items.Count != 1 || layers.Any(l => !l.Shown))
            throw new InvalidDataException("Layer search changed visibility.");
        LayerSearch.Clear();
        var row = layers.Single(l => l.Pair is [10, 2]);
        row.Shown = false;
        var target = new System.Windows.Controls.Button { DataContext = row };
        IsolateLayer(target, new System.Windows.RoutedEventArgs());
        if (layers.Count(l => l.Shown) != 1 || !row.Shown || EditableSelection() != null)
            throw new InvalidDataException("Isolate did not clear the previous selection.");
        RestoreLayers(target, new System.Windows.RoutedEventArgs());
        if (row.Shown || layers.Count(l => l.Shown) != 1)
            throw new InvalidDataException("Failed to restore layer visibility.");
        Reveal(true);
    }

    private async Task SmokeOverview()
    {
        Canvas.UpdateLayout();
        Canvas.Fit();
        var view = Canvas.Snapshot;
        Canvas.Present(await Request(view), view);
        if (!Canvas.OverviewBounds.IsEmpty) throw new InvalidDataException("Overview obscures the fitted cell.");
        if (view.Width < 390 || view.Height < 255) return;
        Canvas.Zoom(5);
        var map = Canvas.OverviewBounds;
        var zoom = Canvas.Snapshot;
        if (map.IsEmpty || !Canvas.RecenterOverview(map.TopLeft) || Canvas.Snapshot.Center == zoom.Center ||
            Canvas.Snapshot.Scale != zoom.Scale)
            throw new InvalidDataException("Overview navigation failed.");
        Canvas.Fit();
    }

    private async Task SmokeMarquee()
    {
        SetTool(Mode.Marquee);
        Canvas.UpdateLayout();
        var view = Canvas.Snapshot;
        var frame = await Request(view);
        Canvas.Present(frame, view);
        var low = view.Screen(new(-2500, -2500));
        var high = view.Screen(new(2500, 2500));
        var corner = view.Screen(new(1100, 1100));
        var opposite = view.Screen(new(-2100, -1100));

        // A reverse drag partially crosses the polygon but only contains the rectangle.
        Canvas.BeginGesture(corner, false);
        Canvas.MoveGesture(opposite);
        if (Canvas.EndGesture(opposite, false) != null || Canvas.Snapshot != view || EditableSelection() is not [0])
            throw new InvalidDataException("Marquee changed the view or selected a partial shape.");
        Canvas.SelectBox(view.Screen(new(-100, -100)), high, true);
        if (EditableSelection() is not [0, 1] || !BooleanActions.IsEnabled)
            throw new InvalidDataException("Shift-marquee failed to add a Boolean operand.");
        Canvas.SelectBox(low, high, false);
        if (EditableSelection() is not [0, 1, 2])
            throw new InvalidDataException("Marquee did not include the path in record order.");
        SetTool(Mode.Select);
        var pick = view.Screen(new(1500, 1500));
        Canvas.Pick(pick, extend: true);
        if (EditableSelection() is not [0, 2]) throw new InvalidDataException("Shift-click did not remove the polygon.");
        Canvas.Pick(pick, extend: true);
        if (EditableSelection() is not [0, 2, 1]) throw new InvalidDataException("Shift-click lost operand order.");

        // Inject incomplete and oversized frames to exercise the same guards as a live viewport.
        SetTool(Mode.Marquee);
        Canvas.SelectBox(corner, opposite, false);
        int warnings = 0;
        void Warn(string _) => warnings++;
        Canvas.DraftError += Warn;
        try
        {
            void MustReject(Frame candidate, View rendered)
            {
                int prior = warnings;
                Canvas.Present(candidate, rendered);
                Canvas.SelectBox(low, high, false);
                if (warnings != prior + 1 || Canvas.Selection is not [{ Element: 0 }])
                    throw new InvalidDataException("Unsafe marquee changed the previous selection or failed silently.");
            }
            MustReject(frame with { Truncated = true }, view);
            MustReject(frame, view with { Scale = view.Scale * 2 });
            var rect = frame.Items.Single(i => i.Element == 0);
            var overflow = Enumerable.Range(0, 4097).Select(index => rect with { Element = index }).ToArray();
            MustReject(new Frame(overflow, false), view);
        }
        finally
        {
            Canvas.DraftError -= Warn;
            Canvas.Present(frame, view);
            SetTool(Mode.Select);
        }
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
