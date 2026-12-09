try {
  if (!localStorage.getItem("layout_bubble_migrated")) {
    const s = JSON.parse(localStorage.getItem("mx_local_settings") || "{}");
    s.layout = "bubble";
    localStorage.setItem("mx_local_settings", JSON.stringify(s));
    localStorage.setItem("layout_bubble_migrated", "1");
  }
} catch {}
window.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.isComposing || e.repeat) return;
  if (!location.hash.startsWith("#/room/")) return;
  const t = e.target;
  if (t && t.closest && t.closest(".mx_ThreadView")) return;
  const spaceSearch = t && t.tagName === "INPUT" && !t.value && t.closest(".mx_SpaceHierarchy_search");
  if (t && !spaceSearch && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT")) return;
  if (document.querySelector(".mx_Dialog_wrapper, .mx_ContextualMenu, .mx_ReplyPreview, .mx_EditMessageComposer, .mx_Autocomplete_Completion, .mx_RoomView_searchResultsPanel")) return;
  const room = decodeURIComponent(location.hash.slice(7).split(/[/?]/)[0]);
  let space = null;
  try { space = localStorage.getItem("mx_active_space"); } catch {}
  const target = space && space.startsWith("!") && space !== room ? "#/room/" + space : "#/home";
  setTimeout(() => { location.hash = target; });
}, true);
