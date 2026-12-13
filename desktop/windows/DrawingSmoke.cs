using System.IO;

namespace Layouttk;

// Keep the engine checks independent of WPF so the bridge can also run on a build host.
internal static class DrawingSmoke
{
    internal static async Task Run(Engine engine)
    {
        const string root = "TOP";
        var empty = await engine.New();
        if (empty.DbuNm != 1 || empty.TopCells is not [root] || empty.Layers.Length != 0 || empty.Dirty)
            throw new InvalidDataException("Unexpected blank layout.");
        await engine.Draw(root, [1, 0], "rectangle", [[-2000, -1000], [1000, 1000]], 0);
        await engine.Draw(root, [1, 0], "polygon", [[0, 0], [2000, 0], [2000, 2000], [0, 2000]], 0);
        await engine.Draw(root, [4, 2], "path", [[-500, -2000], [2200, -2000]], 100);
        var path = await engine.Geometry(root, 2);
        if (path.Kind != "path" || path.Width != 100 || path.Points.Length != 2)
            throw new InvalidDataException("Expected path centerline and width.");
        path.Points[0][0] = -750;
        await engine.Reshape(root, 2, path.Points, 120);
        var updated = await engine.Geometry(root, 2);
        if (updated.Width != 120 || updated.Points[0][0] != -750)
            throw new InvalidDataException("Stored path edits were lost.");
        var polygon = await engine.Geometry(root, 1);
        polygon.Points[1][0] = 1800;
        await engine.Reshape(root, 1, polygon.Points, null);
        if ((await engine.Geometry(root, 1)).Points[1][0] != 1800)
            throw new InvalidDataException("Stored polygon edits were lost.");
        await engine.Undo();
        var moved = await engine.Translate(root, [0, 1], 125, -50);
        if (!moved.Dirty || (await engine.Geometry(root, 0)).Points[0][0] != -1875 ||
            (await engine.Geometry(root, 1)).Points[0][1] != -50)
            throw new InvalidDataException("Selection translation failed.");
        var deleted = await engine.Delete(root, [2]);
        if (deleted.Layers.Length != 1) throw new InvalidDataException("Deleted layer still in inventory.");
        await engine.Undo();
        await engine.Redo();
        foreach (string operation in new[] { "union", "intersection", "difference", "xor" })
        {
            var combined = await engine.Boolean(root, [1, 0], operation, [5, 3], true);
            if (!combined.Layers.Any(l => l.Number == 5 && l.Datatype == 3) || combined.Layers.Length != 2)
                throw new InvalidDataException($"Failed {operation} with originals.");
            if ((await engine.Undo()).Revision != deleted.Revision)
                throw new InvalidDataException($"Expected a single undo step for {operation}.");
        }
        await engine.Boolean(root, [1, 0], "difference", [7, 8], false);
        var view = await engine.Render(root, [-5000, -5000, 5000, 5000], null, 1);
        if (view.Items is not [{ Editable: true, BooleanEligible: true, Layer: [7, 8] } result] ||
            result.Points.Min(p => p[0]) != 125)
            throw new InvalidDataException("Boolean input order or result layer was lost.");
        var directory = Directory.CreateTempSubdirectory("layouttk-drawing-");
        try
        {
            foreach (string extension in new[] { "gds", "oas" })
            {
                string output = Path.Combine(directory.FullName, $"draw.{extension}");
                await engine.SaveAs(output);
                if (!(await engine.Compare(output, root)).GeometryEqual)
                    throw new InvalidDataException($"Drawing failed {extension} readback.");
            }
        }
        finally { directory.Delete(true); }
        await Workbench(engine);
        await Precision(engine);
    }

    private static async Task Precision(Engine engine)
    {
        const string root = "TOP";
        await engine.New();
        var empty = await engine.AddCell("PAD");
        if (empty.TopCells.Length != 2 || !empty.TopCells.Contains("PAD"))
            throw new InvalidDataException("New cell was not independent.");
        await engine.Draw("PAD", [1, 0], "rectangle", [[0, 0], [50, 100]], 0);
        var pad = await engine.Place(root, "PAD", [500, -300], 90, false);
        var placedRules = await engine.Drc(root, [1, 0], 0, 0, 0, 6000);
        if (pad.TopCells is not [root] || placedRules.Issues is not [{ Rule: "area", Actual: 5000,
            Bounds: [400, -300, 500, -250], Sources: [var padSource] }] || !padSource.StartsWith("PAD#0"))
            throw new InvalidDataException("Placed cell check lost mapped bounds or source identity.");
        await engine.New();
        await engine.Draw(root, [1, 0], "path", [[-100, 21], [100, 21]], 10);
        var frame = await engine.Render(root, [-200, -200, 200, 200], null, 1);
        if (frame.SnapTruncated || frame.SnapPoints is not { Length: 3 } points ||
            !points.Any(p => p is [-100, 21, 0, 0]) || !points.Any(p => p is [0, 21, 0, 1]))
            throw new InvalidDataException("Missing path centerline snap targets.");

        var ring = new RingParameters([8, 2], 5000, 500, 200, 16000);
        await engine.RingPcell(root, [100, 200], ring);
        var first = await engine.Instance(root, 1);
        if (first is not { Origin: [100, 200], Array: false, Pcell: { Layer: [8, 2], Radius: 5000 } })
            throw new InvalidDataException("Ring instance parameters missing.");
        var nested = await engine.Render(root, [-10000, -10000, 10000, 10000], [[8, 2]], 1);
        if (nested.Items.Length != 5 || nested.SnapPoints is not [])
            throw new InvalidDataException("Child geometry leaked into the direct snap targets.");
        var drc = await engine.Drc(root, [8, 2], 0, 0, 0, 9000000);
        if (!drc.Issues.Any(i => i is { Rule: "area", Actual: 8000000, Bounds: [-7900, -5750, 8100, -5250],
                Sources: [var source] } && source.Contains(first.Target)))
            throw new InvalidDataException("Missing placed bus area or source.");

        await engine.Place(root, first.Target, [25000, 0], 0, false);
        var placed = await engine.Place(root, first.Target, [24000, 500], 90, true, 2);
        if (await engine.Instance(root, 2) is not { Origin: [24000, 500], Angle: 90, Mirror: true })
            throw new InvalidDataException("Placement transform was lost.");
        await engine.RingPcell(root, [100, 200], ring with { Gap = 350 }, 1);
        if ((await engine.Instance(root, 1)).Pcell?.Gap != 350 ||
            (await engine.Instance(root, 2)).Pcell?.Gap != 200 ||
            (await engine.Undo()).Revision != placed.Revision)
            throw new InvalidDataException("Updating one PCell changed another placement.");
        var removed = await engine.RemoveInstance(root, 2);
        if (!removed.Cells.Any(c => c.Name == first.Target) || (await engine.Undo()).Revision != placed.Revision)
            throw new InvalidDataException("Removing a placement lost the child definition or history.");

        var folder = Directory.CreateTempSubdirectory("layouttk-precision-");
        try
        {
            var paths = new[] { "cells.gds", "cells.oas" }.Select(name => Path.Combine(folder.FullName, name)).ToArray();
            foreach (var path in paths) await engine.SaveAs(path);
            foreach (var path in paths)
            {
                await engine.Open(path);
                var visible = await engine.Render(root, [-9000, -9000, 9000, 9000], [[8, 2]], 1);
                var element = visible.Items.First().InstanceElement ?? throw new InvalidDataException("No placed geometry.");
                if ((await engine.Instance(root, element)).Pcell is not { Radius: 5000, Gap: 200 })
                    throw new InvalidDataException("Reopened placement lost its stored ring parameters.");
            }
        }
        finally { folder.Delete(true); }
    }

    private static async Task Workbench(Engine engine)
    {
        const string root = "TOP";
        await engine.New();
        await engine.Draw(root, [1, 0], "rectangle", [[1, 0], [51, 100]], 0);
        var source = await engine.Draw(root, [1, 0], "rectangle", [[71, 0], [121, 100]], 0);
        var rules = await engine.InspectRules(root, [1, 0], 10, 60, 30);
        if (rules.Checked != 2 || rules.Skipped != 0 || rules.Truncated ||
            !rules.Issues.Any(i => i is { Rule: "off_grid", Actual: 1, Required: 10 }) ||
            !rules.Issues.Any(i => i is { Rule: "width", Actual: 50, Required: 60 }) ||
            !rules.Issues.Any(i => i is { Rule: "space", Actual: 20, Required: 30, Elements: [0, 1] }) ||
            rules.Issues.Any(i => i.Bounds.Length != 4))
            throw new InvalidDataException("Unexpected local rule diagnostics.");
        var spacing = await engine.Drc(root, [1, 0], 0, 0, 30, 0);
        if (spacing.Issues is not [{ Rule: "space", Focus: [51, 40, 71, 60], Bounds: [1, 0, 121, 100] }] ||
            rules.Issues.Any(i => i.Focus != null))
            throw new InvalidDataException("The closest gap and complete record bounds must remain distinct.");

        // The joint pivot is (61, 50). Also exercise an explicit origin.
        await engine.Transform(root, [0, 1], "rotate_ccw");
        if ((await engine.Geometry(root, 0)).Points[0] is not [111, -10] ||
            (await engine.Geometry(root, 1)).Points[0] is not [111, 60] ||
            (await engine.Undo()).Revision != source.Revision)
            throw new InvalidDataException("Rotation did not use the joint selection pivot.");
        await engine.Transform(root, [0, 1], "flip_x", [0, 0]);
        if ((await engine.Geometry(root, 1)).Points[0] is not [-71, 0])
            throw new InvalidDataException("Explicit mirror pivot was lost.");
        await engine.Undo();

        var grid = await engine.Duplicate(root, [1, 0], 2, 2, 500, -500);
        if ((await engine.Geometry(root, 6)).Points[0] is not [501, -500] ||
            (await engine.Geometry(root, 7)).Points[0] is not [571, -500])
            throw new InvalidDataException("Duplicate grid order or signed pitch changed.");
        await engine.Relayer(root, [6, 7], [7, 1]);
        if ((await engine.Geometry(root, 7)).Layer is not [7, 1] ||
            (await engine.Geometry(root, 1)).Layer is not [1, 0] ||
            (await engine.Undo()).Revision != grid.Revision || (await engine.Undo()).Revision != source.Revision)
            throw new InvalidDataException("Changing copied layers affected the originals or history.");

        var inputs = await engine.Draw(root, [2, 0], "rectangle", [[26, -20], [95, 120]], 0);
        await engine.LayerBoolean(root, [1, 0], [2, 0], "intersection", [3, 1]);
        var frame = await engine.Render(root, [-200, -200, 200, 200], null, 1);
        var bounds = frame.Items.Where(i => i.Layer is [3, 1]).OrderBy(i => i.LocalBounds![0]).ToArray();
        if (frame.Truncated || frame.Items.Length != 5 ||
            bounds is not [{ LocalBounds: [26, 0, 51, 100] }, { LocalBounds: [71, 0, 95, 100] }] ||
            (await engine.Undo()).Revision != inputs.Revision)
            throw new InvalidDataException("Layer intersection lost a source or a result.");

        await engine.Ring(root, [9, 0], [0, 0], 5000, 500, 200, 16000);
        var ring = await engine.Render(root, [-9000, -9000, 9000, 9000], [[9, 0]], 1);
        if (ring.Truncated || ring.Items.Length != 5 ||
            !ring.Items.Any(i => i.LocalBounds is [-8000, -5950, 8000, -5450]) ||
            (await engine.Undo()).Revision != inputs.Revision)
            throw new InvalidDataException("Ring insertion lost the bus, gap or atomic undo.");
    }
}
