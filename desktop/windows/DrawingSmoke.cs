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
