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
    }
}
