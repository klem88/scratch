'use strict';

const MANIFEST_URL = '/manifest.json';

let allEntries = [];
let activeDate = null;

async function init() {
  try {
    const res = await fetch(MANIFEST_URL);
    if (!res.ok) throw new Error(`manifest fetch failed: ${res.status}`);
    const { entries } = await res.json();
    allEntries = entries || [];

    updateDateChip();

    if (allEntries.length === 0) {
      showEmptyState();
      return;
    }

    renderFeatured(allEntries[0]);
    renderArchiveGrid(allEntries.slice(1));
  } catch (err) {
    console.error('Gallery init error:', err);
    showEmptyState();
  }
}

function updateDateChip() {
  const chip = document.getElementById('date-chip');
  if (chip) {
    chip.textContent = new Date().toLocaleDateString('en-US', {
      month: 'long', day: 'numeric', year: 'numeric'
    });
  }
}

function renderFeatured(entry) {
  activeDate = entry.date;

  const frame = document.getElementById('featured-frame');
  const title = document.getElementById('featured-title');
  const desc = document.getElementById('featured-desc');
  const source = document.getElementById('featured-source');
  const prLink = document.getElementById('featured-pr');
  const dataCount = document.getElementById('featured-datacount');

  if (frame) frame.src = `/viz/${entry.date}/viz.html`;
  if (title) title.textContent = entry.title || 'Untitled';
  if (desc) desc.textContent = entry.description || '';
  if (source) source.textContent = entry.source_name || entry.source_id || '';
  if (prLink && entry.pr_url) {
    prLink.href = entry.pr_url;
    prLink.textContent = `PR #${entry.pr_number}`;
    prLink.style.display = '';
  } else if (prLink) {
    prLink.style.display = 'none';
  }
  if (dataCount) {
    dataCount.textContent = entry.data_points_count
      ? `${entry.data_points_count.toLocaleString()} data points`
      : '';
  }

  // Mark active card
  document.querySelectorAll('.archive-card').forEach(c => {
    c.classList.toggle('active', c.dataset.date === entry.date);
  });

  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function renderArchiveGrid(entries) {
  const grid = document.getElementById('archive-grid');
  if (!grid) return;
  grid.innerHTML = '';

  entries.forEach(entry => {
    const card = document.createElement('div');
    card.className = 'archive-card';
    card.dataset.date = entry.date;

    const bg = entry.thumb_color || thumbColorFromDate(entry.date);
    card.innerHTML = `
      <div class="card-thumb" style="background:${bg}">
        <span>${initials(entry.title)}</span>
      </div>
      <div class="card-body">
        <div class="card-date">${entry.date}</div>
        <div class="card-title">${escHtml(entry.title || 'Untitled')}</div>
      </div>`;

    card.addEventListener('click', () => renderFeatured(entry));
    grid.appendChild(card);
  });
}

function showEmptyState() {
  const el = document.getElementById('empty-state');
  if (el) el.style.display = 'block';
  const featured = document.getElementById('featured');
  if (featured) featured.style.display = 'none';
}

function initials(title) {
  if (!title) return '?';
  return title.split(/\s+/).slice(0, 2).map(w => w[0]).join('').toUpperCase();
}

function escHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function thumbColorFromDate(date) {
  let h = 0;
  for (const c of date) h = (h * 31 + c.charCodeAt(0)) & 0xffff;
  return `hsl(${h % 360}, 60%, 12%)`;
}

document.addEventListener('DOMContentLoaded', init);
