/** What the pad stage shows while nothing is loaded. */
export function EmptyState() {
  return (
    <div className="empty-state">
      <b>No duckyPad loaded</b>
      <p>Connect a duckyPad, or open a backup or profile folder, to view its keys.</p>
    </div>
  );
}
