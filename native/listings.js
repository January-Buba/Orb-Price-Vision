// Read only rendered item cards and their asking prices. Never inspect browser storage.
(() => {
  const clean = node => (node?.innerText || '').trim().slice(0, 2048);
  const modsHeader = item => Array.from(item.querySelectorAll('.itemHeader .lc, .item-popup__header-line, .itemHeader .itemName, .itemHeader .itemType')).map(clean).filter(Boolean);
  const rows = [];
  const sellers = new Map();
  for (const card of document.querySelectorAll('.search-results .result-row, .resultset .row, .results .row[data-id], .resultset [data-id], .result, .search-result')) {
    if (!card.getClientRects().length) continue;
    const item = card.querySelector('.itemBox, .item-box, .itemPopupContainer, .item-popup, .item-popup-container');
    const price = card.querySelector('.price, .listing-price, .buyout');
    if (!item || !price) continue;
    const name = clean(item.querySelector('.name, .itemName, .item-name'));
    const base = clean(item.querySelector('.typeLine, .type-line, .baseType, .itemType'));
    const header = clean(item.querySelector('.itemHeader, .item-header, .item-popup__header, .header'));
    const head = header.split('\n').filter(Boolean);
    if (head.length < 2) {
      const titles = modsHeader(item);
      if (titles.length > 1) head.splice(0,head.length,...titles);
    }
    const icon = price.querySelector('img');
    const currency = [icon?.alt, icon?.title, icon?.src.split('/').pop()?.split('?')[0],
       price.querySelector('[data-currency]')?.getAttribute('data-currency')].filter(Boolean).join(" ");
    const mods = sel => Array.from(item.querySelectorAll(sel)).filter(el => el.getClientRects().length)
      .flatMap(el => clean(el).split('\n')).map(s => s.trim()).filter(Boolean).slice(0,24);
    const statLines = mods('.explicitMod, .explicit-mod, .explicit, .fracturedMod, .craftedMod');
    const classes = item.className + " " + (item.querySelector(".itemHeader, .item-popup__header")?.className || "");
    const rarity = /unique/i.test(classes) ? "Unique" : /gem/i.test(classes) ? "Gem" : /rare/i.test(classes) ? "Rare" : /magic/i.test(classes) ? "Magic" : "";
    // Assign a page-local number. Never export account names.
    const account = clean(card.querySelector('.accountName, .account-name, .seller-name, a[href*="/account/view-profile/"]')).toLowerCase();
    if (account && !sellers.has(account)) sellers.set(account,sellers.size+1);
    const gone = card.matches('.gone, .sold, .unavailable') || !!card.querySelector('.item-gone, .listing-removed');
    rows.push({rarity,seller:sellers.get(account),gone,properties:clean(item),name:(name || head[0] || "").split("\n")[0],base:(base || head[head.length-1] || "").split("\n").pop(),
      mods:statLines.length ? statLines : clean(item).split('\n').slice(0,35),
      implicit:mods('.implicitMod, .implicit-mod, .implicit'),
      price:clean(price).slice(0,120),currency:currency.slice(0,100)});
    if (rows.length === 30) break;
  }
  return rows;
})()
