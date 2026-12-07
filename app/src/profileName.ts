/** Preview the core's profile_store.clean_input and profile_names.is_name_taken. */
export function profileNamePreview(raw: string, names: readonly string[], skip: number | null) {
  const printable = raw.replace(/[^\x20-\x7e]|[<>:"/\\|?*]/g, '').replace(/ +/g, ' ');
  const name = printable.slice(0, 15).trim().replace(/[. ]+$/, '');
  const clash = names.findIndex((other, row) =>
    row !== skip && other.replace(/[. ]+$/, '').toLowerCase() === name.toLowerCase());
  return { name, clash };
}
