using System.Windows;
using System.Windows.Input;
using System.Windows.Media;

namespace Layouttk;

public sealed partial class LayoutCanvas
{
    private const int SnapRadius = 9, BucketSize = 2 * SnapRadius;
    private enum SnapKind { Vertex, Midpoint, Grid }
    private readonly record struct Target(World Position, SnapKind Kind);
    private readonly record struct Candidate(Point Screen, int Element, Target Target);
    private readonly Dictionary<(int X, int Y), List<Candidate>> targets = [];
    private bool smartSnap = true;
    internal bool SmartSnap
    {
        get => smartSnap;
        set
        {
            smartSnap = value;
            InvalidateVisual();
        }
    }

    // Bucket exact stored vertices and integral midpoints once per frame. The displayed
    // path stroke and decimated polygon outlines never enter the snap index.
    private void IndexTargets(Frame frame, View view)
    {
        targets.Clear();
        if (frame.SnapPoints == null) return;
        foreach (var row in frame.SnapPoints)
        {
            if (row is not [var x, var y, var element, var kind] || element is < 0 or > int.MaxValue ||
                kind is not (0 or 1)) continue;
            var position = new World(x, y);
            var p = view.Screen(position);
            if (p.X < 0 || p.X > view.Width || p.Y < 0 || p.Y > view.Height) continue;
            var key = ((int)(p.X / BucketSize), (int)(p.Y / BucketSize));
            if (!targets.TryGetValue(key, out var bucket)) targets[key] = bucket = [];
            bucket.Add(new Candidate(p, (int)element, new Target(position, (SnapKind)kind)));
        }
    }

    internal World Snap(Point point, bool bypass = false, int? exclude = null) =>
        FindTarget(point, bypass, exclude).Position;

    private Target LiveTarget(Point point, int? exclude = null) =>
        FindTarget(point, Keyboard.Modifiers.HasFlag(ModifierKeys.Alt), exclude);

    private Target FindTarget(Point point, bool bypass, int? exclude)
    {
        var at = Current.At(point);
        var best = new Target(new(SnapDbu(at.X), SnapDbu(at.Y)), SnapKind.Grid);
        if (!SmartSnap || bypass || !HasCurrentFrame || targets.Count == 0) return best;
        int column = (int)Math.Floor(point.X / BucketSize);
        int row = (int)Math.Floor(point.Y / BucketSize);
        double limit = SnapRadius * SnapRadius;
        for (int x = column - 1; x <= column + 1; x++)
        for (int y = row - 1; y <= row + 1; y++)
        {
            if (!targets.TryGetValue((x, y), out var bucket)) continue;
            foreach (var item in bucket)
            {
                if (item.Element == exclude) continue;
                double distance = (point - item.Screen).LengthSquared;
                if (distance > limit || distance == limit && (int)item.Target.Kind >= (int)best.Kind) continue;
                best = item.Target;
                limit = distance;
            }
        }
        return best;
    }

    private void DrawTarget(DrawingContext dc, Target target)
    {
        var p = Current.Screen(target.Position);
        if (target.Kind == SnapKind.Grid)
        {
            dc.DrawEllipse(palette.Selection.Brush, new Pen(Backdrop, 1.5), p, 4, 4);
            return;
        }
        bool diamond = target.Kind == SnapKind.Midpoint;
        if (diamond) dc.PushTransform(new RotateTransform(45, p.X, p.Y));
        var mark = new Rect(p.X - 5, p.Y - 5, 10, 10);
        dc.DrawRoundedRectangle(Backdrop, palette.Halo, mark, 1.5, 1.5);
        dc.DrawRoundedRectangle(null, palette.Selection, mark, 1.5, 1.5);
        dc.DrawEllipse(palette.Selection.Brush, null, p, 1.5, 1.5);
        if (diamond) dc.Pop();
    }

    private void ReportPointer()
    {
        if (IsDrawing || handleDrag != null)
        {
            var target = LiveTarget(cursor, handles?.Element);
            string partial = SmartSnap && lastFrame?.SnapTruncated == true ? " · partial" : "";
            StatusChanged?.Invoke($"{target.Kind}{partial}   X  {target.Position.X:0}    Y  {target.Position.Y:0}  DBU");
            return;
        }
        var at = Current.At(cursor);
        StatusChanged?.Invoke($"X  {at.X:0}    Y  {at.Y:0}  DBU");
    }

    private void ModifierChanged(KeyEventArgs e)
    {
        var key = e.Key == Key.System ? e.SystemKey : e.Key;
        if (key is not (Key.LeftAlt or Key.RightAlt) || !IsDrawing && !HasHandles) return;
        // Refresh the stationary pointer too. Suppress menu activation during a gesture.
        InvalidateVisual();
        ReportPointer();
        e.Handled = true;
    }

    protected override void OnPreviewKeyDown(KeyEventArgs e)
    {
        base.OnPreviewKeyDown(e);
        ModifierChanged(e);
    }

    protected override void OnPreviewKeyUp(KeyEventArgs e)
    {
        base.OnPreviewKeyUp(e);
        ModifierChanged(e);
    }
}
