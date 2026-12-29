const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, run, Approval, t, locale, Empty, openNotification } = window.DashHub;

const hour = (t) => new Date(t * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });

function Item({ w, n }) {
  const drag = hooks.useRef(null);
  const slide = (el, dx) => {
    el.style.transition = dx ? "none" : "";
    el.style.transform = dx ? `translateX(${dx}px)` : "";
    el.style.opacity = dx ? String(Math.max(0.15, 1 - Math.abs(dx) / 240)) : "";
  };
  return html`
    <li class=${`nl-item${n.open || n.page || n.tap ? " nl-open" : ""}`} data-noswipe="x"
      onPointerDown=${(e) => {
        if (!editing.value && !e.target.closest(".approval-controls")) drag.current = { x: e.clientX, y: e.clientY, on: false };
      }}
      onPointerMove=${(e) => {
        const d = drag.current;
        if (!d) return;
        const dx = e.clientX - d.x;
        if (!d.on && Math.abs(dx) > 12 && Math.abs(dx) > Math.abs(e.clientY - d.y) * 1.5) {
          d.on = true;
          e.currentTarget.setPointerCapture(e.pointerId);
        }
        if (d.on) slide(e.currentTarget, dx);
      }}
      onPointerUp=${(e) => {
        const d = drag.current;
        drag.current = null;
        if (d && !d.on) return openNotification(n);
        if (!d) return;
        if (Math.abs(e.clientX - d.x) > 90) run(w, "notifications.dismiss", { id: n.id });
        else slide(e.currentTarget, 0);
      }}
      onPointerCancel=${(e) => {
        drag.current = null;
        slide(e.currentTarget, 0);
      }}>
      <span class="nl-app" data-fit="0.8">${n.app}</span>
      <span class="nl-time">${hour(n.time)}</span>
      <span class="nl-title">${n.title}</span>
      ${n.body && html`<span class="nl-body">${n.body}</span>`}
      ${n.approval_id && html`<${Approval} id=${n.approval_id} />`}
    </li>`;
}

function List({ w }) {
  const items = [...(state.value.notifications?.list ?? [])].reverse();
  if (!items.length) {
    return html`<${Empty} icon="bell" title=${t("notifications.nothing_new")} hint=${t("notifications.notifications_from_windows_and_your_extensions")} />`;
  }
  return html`<ul class="nl">${items.map((n) => html`<${Item} key=${n.id} w=${w} n=${n} />`)}</ul>`;
}

registerWidget("notifications.list", List);
