using System.Numerics;
using System.Windows.Media;
using System.Windows.Media.Media3D;

namespace Layouttk;

// Small frozen indexed meshes can cross the WPF dispatcher boundary. Keep
// normal discontinuities at cap/wall junctions without creating a visual per box.
internal sealed class StackModel : IStackSurface
{
    // Build into plain lists. Mutating a WPF collection per vertex incurs
    // dispatcher and change-notification overhead even before it is displayed.
    private readonly List<Point3D> positions = [];
    private readonly List<Vector3D> normals = [];
    private readonly List<int> indices = [];
    private readonly List<MeshGeometry3D> chunks = [];

    public static MeshGeometry3D[][] Build(Mesh3D mesh, StackCut cut, CancellationToken token)
    {
        var result = new MeshGeometry3D[mesh.Layers.Length][];
        int offset = 0;
        for (int i = 0; i < mesh.Layers.Length; ++i)
        {
            var layer = mesh.Layers[i];
            var model = new StackModel();
            int bytes = (layer.Boxes + layer.Edges) * 16 + layer.Caps * 24;
            cut.Emit(layer, mesh.Data.AsSpan(offset, bytes), model, token);
            offset += bytes;
            model.Flush();
            result[i] = model.chunks.ToArray();
        }
        return result;
    }

    private void Flush()
    {
        if (positions.Count == 0) return;
        var current = new MeshGeometry3D {
            Positions = new Point3DCollection(positions), Normals = new Vector3DCollection(normals),
            TriangleIndices = new Int32Collection(indices)
        };
        current.Freeze();
        chunks.Add(current);
        positions.Clear();
        normals.Clear();
        indices.Clear();
    }

    private void Add(Vector2 p, int height, Vector3D normal)
    {
        positions.Add(new Point3D(p.X, p.Y, height));
        normals.Add(normal);
    }

    private void Index(int a, int b, int c)
    {
        indices.Add(a);
        indices.Add(b);
        indices.Add(c);
    }

    public void Cap(Vector2 a, Vector2 b, Vector2 c, Vector2? d = null)
    {
        int i = positions.Count;
        var up = new Vector3D(0, 0, 1);
        Add(a, 1, up); Add(b, 1, up); Add(c, 1, up);
        Add(a, 0, -up); Add(b, 0, -up); Add(c, 0, -up);
        Index(i, i+1, i+2);
        Index(i+5, i+4, i+3);
        // Each rectangular cap shares the two vertices on its diagonal.
        if (d is Vector2 fourth)
        {
            Add(fourth, 1, up);
            Add(fourth, 0, -up);
            Index(i, i+2, i+6);
            Index(i+7, i+5, i+3);
        }
        if (i >= 18000) Flush();
    }

    public void Wall(Vector2 a, Vector2 b)
    {
        int i = positions.Count;
        var normal = new Vector3D(b.Y - a.Y, a.X - b.X, 0);
        normal.Normalize();
        Add(a, 0, normal); Add(b, 0, normal); Add(b, 1, normal); Add(a, 1, normal);
        Index(i, i+1, i+2);
        Index(i, i+2, i+3);
        if (i >= 18000) Flush();
    }

    public static GeometryModel3D Grid(double width, double height)
    {
        var grid = new MeshGeometry3D();
        void Strip(double x, double y, double w, double h)
        {
            int i = grid.Positions.Count;
            grid.Positions.Add(new(x, y, -.015));
            grid.Positions.Add(new(x+w, y, -.015));
            grid.Positions.Add(new(x+w, y+h, -.015));
            grid.Positions.Add(new(x, y+h, -.015));
            foreach (var j in new[] { 0, 1, 2, 0, 2, 3 }) grid.TriangleIndices.Add(i+j);
        }
        for (double x = 0; x < width; x += .05) Strip(x, 0, .001, height);
        for (double y = 0; y < height; y += .05) Strip(0, y, width, .001);
        Strip(width, 0, .001, height);
        Strip(0, height, width, .001);
        var model = new GeometryModel3D(grid, new EmissiveMaterial(new SolidColorBrush(Color.FromRgb(37, 59, 79))));
        model.Freeze();
        return model;
    }
}
