#!/usr/bin/env python3
"""Interactive Web Preview Server for Aurora Music Player (Port 3000)."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import ast
import base64
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PLAYER_FILE = ROOT_DIR / "player_aurora_smart_beautiful_fixed_ui_repaint.py"


def _load_embedded_icon_bytes():
    try:
        tree = ast.parse(PLAYER_FILE.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "_CUSTOM_BRAND_ICON_B64":
                        val = ast.literal_eval(node.value)
                        return base64.b64decode(val)
    except Exception:
        pass
    return b""


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Aurora Music Player</title>
  <meta name="description" content="Aurora — десктопный музыкальный плеер с динамической атмосферой обложки, синхронизированным текстом и обходом блокировок" />
  <meta property="og:title" content="Aurora Music Player" />
  <meta property="og:description" content="Aurora — десктопный музыкальный плеер с динамической атмосферой обложки, синхронизированным текстом и обходом блокировок" />
  <link rel="icon" type="image/png" href="/api/app-icon.png" />
  <style>
    :root {
      --ambient-r: 22;
      --ambient-g: 98;
      --ambient-b: 100;
      --bg-base: #080A0D;
      --bg-sidebar: rgba(8, 10, 14, 0.24);
      --bg-bar: rgba(8, 10, 14, 0.34);
      --surface-frosted: rgba(255, 255, 255, 0.075);
      --surface-frosted-hover: rgba(255, 255, 255, 0.13);
      --surface-active: rgba(255, 255, 255, 0.12);
      --surface-card-group: rgba(255, 255, 255, 0.045);
      --border-hairline: rgba(255, 255, 255, 0.08);
      --border-strong: rgba(255, 255, 255, 0.14);
      --text-main: #F4F6F9;
      --text-sub: rgba(244, 246, 249, 0.68);
      --text-muted: rgba(244, 246, 249, 0.45);
      --cta-bg: #FFFFFF;
      --cta-fg: #0E1014;
      --cta-hover: #E9ECEF;
      --slider-track: rgba(255, 255, 255, 0.22);
      --slider-fill: #FFFFFF;
      --coral: #E54B52;
      --coral-soft: rgba(229, 75, 82, 0.16);
      --shadow-cover: 0 22px 54px rgba(0, 0, 0, 0.46);
    }

    body.light-theme {
      --bg-base: #F3F5F8;
      --bg-sidebar: rgba(255, 255, 255, 0.56);
      --bg-bar: rgba(255, 255, 255, 0.72);
      --surface-frosted: rgba(16, 18, 22, 0.055);
      --surface-frosted-hover: rgba(16, 18, 22, 0.10);
      --surface-active: rgba(16, 18, 22, 0.09);
      --surface-card-group: rgba(255, 255, 255, 0.68);
      --border-hairline: rgba(16, 18, 22, 0.09);
      --border-strong: rgba(16, 18, 22, 0.15);
      --text-main: #101216;
      --text-sub: rgba(16, 18, 22, 0.68);
      --text-muted: rgba(16, 18, 22, 0.48);
      --cta-bg: #101216;
      --cta-fg: #FFFFFF;
      --cta-hover: #252A33;
      --slider-track: rgba(16, 18, 22, 0.16);
      --slider-fill: #101216;
      --coral: #D93842;
      --coral-soft: rgba(217, 56, 66, 0.12);
      --shadow-cover: 0 18px 42px rgba(16, 18, 22, 0.18);
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
    }

    html, body {
      height: 100%;
      width: 100%;
      overflow: hidden;
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Plus Jakarta Sans', Roboto, sans-serif;
      -webkit-font-smoothing: antialiased;
    }

    body {
      background-color: var(--bg-base);
      background-image:
        radial-gradient(ellipse 90% 72% at 62% 16%, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.78), transparent 72%),
        radial-gradient(ellipse 68% 60% at 14% 78%, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.34), transparent 74%),
        linear-gradient(180deg, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.36) 0%, rgba(8, 10, 13, 0.92) 82%);
      color: var(--text-main);
      display: flex;
      flex-direction: column;
      transition: background-color 0.35s ease, color 0.25s ease;
    }

    body.light-theme {
      background-image:
        radial-gradient(ellipse 90% 70% at 62% 16%, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.16), transparent 72%),
        radial-gradient(ellipse 68% 60% at 14% 78%, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.09), transparent 74%),
        linear-gradient(180deg, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.08) 0%, rgba(243, 245, 248, 0.96) 80%);
    }

    button {
      font-family: inherit;
      color: inherit;
      border: none;
      background: none;
      cursor: pointer;
    }

    button:focus-visible,
    input:focus-visible {
      outline: 2px solid var(--text-main);
      outline-offset: 2px;
    }

    /* Workspace Layout */
    .workspace {
      flex: 1;
      display: flex;
      min-height: 0;
      position: relative;
    }

    /* Translucent Left Sidebar */
    .sidebar {
      width: 216px;
      flex-shrink: 0;
      background: var(--bg-sidebar);
      border-right: 1px solid var(--border-hairline);
      backdrop-filter: blur(22px);
      -webkit-backdrop-filter: blur(22px);
      padding: 16px 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      z-index: 10;
    }

    .brand-row {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 4px 10px 14px;
    }

    .brand-logo {
      width: 28px;
      height: 28px;
      border-radius: 8px;
      overflow: hidden;
      flex-shrink: 0;
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid var(--border-hairline);
    }

    .brand-logo img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }

    .brand-name {
      font-size: 17px;
      font-weight: 800;
      letter-spacing: -0.02em;
      white-space: nowrap;
    }

    .nav-btn {
      width: 100%;
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 9px 12px;
      border-radius: 10px;
      color: var(--text-sub);
      font-size: 13.5px;
      font-weight: 600;
      text-align: left;
      transition: background 0.16s ease, color 0.16s ease;
      white-space: nowrap;
    }

    .nav-btn:hover {
      background: var(--surface-frosted);
      color: var(--text-main);
    }

    .nav-btn.active {
      background: var(--surface-active);
      color: var(--text-main);
    }

    .nav-icon {
      width: 18px;
      height: 18px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      opacity: 0.9;
    }

    .sidebar-divider {
      height: 1px;
      background: var(--border-hairline);
      margin: 10px 6px 8px;
    }

    .sidebar-section-label {
      padding: 2px 10px 6px;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.05em;
      text-transform: uppercase;
      color: var(--text-muted);
    }

    .sidebar-playlists {
      display: flex;
      flex-direction: column;
      gap: 2px;
      overflow-y: auto;
      min-height: 0;
    }

    .sidebar-pl-btn {
      width: 100%;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 6px 8px;
      border-radius: 9px;
      text-align: left;
      transition: background 0.15s ease;
    }

    .sidebar-pl-btn:hover,
    .sidebar-pl-btn.active {
      background: var(--surface-frosted);
    }

    .sidebar-pl-thumb {
      width: 34px;
      height: 34px;
      border-radius: 6px;
      flex-shrink: 0;
      overflow: hidden;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .sidebar-pl-meta {
      min-width: 0;
      flex: 1;
    }

    .sidebar-pl-name {
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-main);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .sidebar-pl-sub {
      font-size: 11px;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .sidebar-footer {
      margin-top: auto;
      padding-top: 10px;
      border-top: 1px solid var(--border-hairline);
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .sidebar-update-btn {
      width: 100%;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 8px 10px;
      border-radius: 10px;
      background: var(--surface-frosted);
      color: var(--text-main);
      font-size: 12.5px;
      font-weight: 600;
      transition: background 0.16s ease;
      white-space: nowrap;
    }

    .sidebar-update-btn:hover {
      background: var(--surface-frosted-hover);
    }

    .update-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: var(--coral);
      flex-shrink: 0;
    }

    /* Main Content Stack */
    .main-stack {
      flex: 1;
      min-width: 0;
      display: flex;
      flex-direction: column;
      position: relative;
      overflow: hidden;
    }

    /* Top Header */
    .topbar {
      height: 62px;
      padding: 12px 28px 8px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-shrink: 0;
      z-index: 5;
    }

    .topbar-left {
      display: flex;
      align-items: center;
      gap: 10px;
      flex: 1;
      min-width: 0;
    }

    .circle-nav-btn {
      width: 32px;
      height: 32px;
      border-radius: 50%;
      background: var(--surface-frosted);
      border: 1px solid var(--border-hairline);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: var(--text-sub);
      flex-shrink: 0;
      transition: background 0.16s ease, color 0.16s ease;
    }

    .circle-nav-btn:hover {
      background: var(--surface-frosted-hover);
      color: var(--text-main);
    }

    .search-pill {
      flex: 1;
      max-width: 440px;
      height: 38px;
      border-radius: 999px;
      background: var(--surface-frosted);
      border: 1px solid var(--border-hairline);
      padding: 0 14px;
      display: flex;
      align-items: center;
      gap: 10px;
      transition: background 0.16s ease, border-color 0.16s ease;
    }

    .search-pill:focus-within {
      background: var(--surface-frosted-hover);
      border-color: var(--border-strong);
    }

    .search-pill input {
      width: 100%;
      background: transparent;
      border: none;
      outline: none;
      color: var(--text-main);
      font-size: 13.5px;
    }

    .search-pill input::placeholder {
      color: var(--text-muted);
    }

    .topbar-right {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }

    .frosted-pill-btn {
      height: 34px;
      padding: 0 14px;
      border-radius: 999px;
      background: var(--surface-frosted);
      border: 1px solid var(--border-hairline);
      color: var(--text-main);
      font-size: 12.5px;
      font-weight: 600;
      display: inline-flex;
      align-items: center;
      gap: 7px;
      white-space: nowrap;
      transition: background 0.16s ease, border-color 0.16s ease;
    }

    .frosted-pill-btn:hover {
      background: var(--surface-frosted-hover);
      border-color: var(--border-strong);
    }

    .avatar-btn {
      width: 34px;
      height: 34px;
      border-radius: 50%;
      background: #2C5E4F;
      color: #FFFFFF;
      font-size: 13px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border: 1px solid var(--border-hairline);
    }

    /* Compact dismissible update strip (only visible when user checks or clicks update) */
    .update-toast {
      margin: 0 28px 10px;
      padding: 10px 16px;
      border-radius: 12px;
      background: var(--surface-frosted);
      border: 1px solid var(--border-strong);
      backdrop-filter: blur(16px);
      display: none;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-shrink: 0;
    }

    .update-toast.visible {
      display: flex;
    }

    .cta-white-pill {
      height: 34px;
      padding: 0 16px;
      border-radius: 999px;
      background: var(--cta-bg);
      color: var(--cta-fg);
      font-size: 13px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      white-space: nowrap;
      transition: background 0.16s ease, transform 0.14s ease;
    }

    .cta-white-pill:hover {
      background: var(--cta-hover);
    }

    /* Scrollable View Container */
    .view-scroll {
      flex: 1;
      overflow-y: auto;
      padding: 8px 28px 28px;
      min-height: 0;
    }

    .view-scroll::-webkit-scrollbar {
      width: 8px;
    }
    .view-scroll::-webkit-scrollbar-thumb {
      background: rgba(255, 255, 255, 0.14);
      border-radius: 999px;
    }
    body.light-theme .view-scroll::-webkit-scrollbar-thumb {
      background: rgba(16, 18, 22, 0.16);
    }

    /* Mood Chips Row */
    .mood-chips {
      display: flex;
      align-items: center;
      gap: 8px;
      overflow-x: auto;
      padding-bottom: 14px;
      margin-bottom: 8px;
      scrollbar-width: none;
    }

    .mood-chips::-webkit-scrollbar {
      display: none;
    }

    .mood-chip {
      height: 32px;
      padding: 0 14px;
      border-radius: 8px;
      background: var(--surface-frosted);
      border: 1px solid var(--border-hairline);
      color: var(--text-main);
      font-size: 12.5px;
      font-weight: 600;
      white-space: nowrap;
      flex-shrink: 0;
      transition: background 0.15s ease, color 0.15s ease;
    }

    .mood-chip:hover {
      background: var(--surface-frosted-hover);
    }

    .mood-chip.active {
      background: var(--cta-bg);
      color: var(--cta-fg);
      border-color: transparent;
    }

    /* Section Headings */
    .section-header {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      margin: 10px 0 14px;
    }

    .section-heading {
      font-size: 20px;
      font-weight: 800;
      letter-spacing: -0.02em;
    }

    .section-link {
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-sub);
      padding: 4px 10px;
      border-radius: 999px;
      border: 1px solid var(--border-hairline);
    }

    .section-link:hover {
      background: var(--surface-frosted);
      color: var(--text-main);
    }

    /* Quick Picks 3-Column Compact Grid (matches 00:00 "Миксы треков") */
    .quick-picks-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px 20px;
      margin-bottom: 28px;
    }

    @media (max-width: 1120px) {
      .quick-picks-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
      }
    }

    .quick-pick-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 6px 8px;
      border-radius: 8px;
      transition: background 0.15s ease;
      min-width: 0;
    }

    .quick-pick-item:hover,
    .quick-pick-item.playing {
      background: var(--surface-frosted);
    }

    .quick-pick-main {
      display: flex;
      align-items: center;
      gap: 12px;
      flex: 1;
      min-width: 0;
      text-align: left;
    }

    .qp-thumb {
      width: 48px;
      height: 48px;
      border-radius: 6px;
      overflow: hidden;
      flex-shrink: 0;
      position: relative;
      display: flex;
      align-items: center;
      justify-content: center;
    }

    .qp-meta {
      min-width: 0;
      flex: 1;
    }

    .qp-title {
      font-size: 13.5px;
      font-weight: 700;
      color: var(--text-main);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .quick-pick-item.playing .qp-title {
      color: #FFFFFF;
    }

    body.light-theme .quick-pick-item.playing .qp-title {
      color: #101216;
    }

    .qp-sub {
      font-size: 12px;
      color: var(--text-sub);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      margin-top: 2px;
    }

    /* Borderless Square Artwork Shelf (matches 00:00 "From your library") */
    .shelf-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(168px, 1fr));
      gap: 18px;
      margin-bottom: 28px;
    }

    .album-tile {
      position: relative;
      display: flex;
      flex-direction: column;
      min-width: 0;
    }

    .album-tile-btn {
      width: 100%;
      text-align: left;
      padding: 6px;
      border-radius: 12px;
      transition: background 0.18s ease;
    }

    .album-tile:hover .album-tile-btn {
      background: var(--surface-frosted);
    }

    .album-cover-box {
      width: 100%;
      aspect-ratio: 1 / 1;
      border-radius: 8px;
      overflow: hidden;
      position: relative;
      margin-bottom: 9px;
      box-shadow: 0 8px 22px rgba(0, 0, 0, 0.28);
    }

    .tile-play-fab {
      position: absolute;
      right: 14px;
      bottom: 58px;
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: var(--cta-bg);
      color: var(--cta-fg);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 14px;
      box-shadow: 0 8px 20px rgba(0, 0, 0, 0.45);
      opacity: 0;
      transform: translateY(6px);
      transition: opacity 0.18s ease, transform 0.18s ease, background 0.15s ease;
    }

    .album-tile:hover .tile-play-fab,
    .tile-play-fab:focus-visible {
      opacity: 1;
      transform: translateY(0);
    }

    .tile-play-fab:hover {
      transform: scale(1.06);
      background: var(--cta-hover);
    }

    .album-name {
      font-size: 13.5px;
      font-weight: 700;
      color: var(--text-main);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .album-sub {
      font-size: 12px;
      color: var(--text-sub);
      margin-top: 2px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    /* Detail Hero (Transparent directly over ambient wash — 00:10 & 00:13 & 00:16) */
    .detail-hero {
      display: flex;
      align-items: flex-end;
      gap: 24px;
      padding: 12px 0 24px;
      background: transparent;
    }

    .detail-cover {
      width: 180px;
      height: 180px;
      border-radius: 10px;
      overflow: hidden;
      flex-shrink: 0;
      box-shadow: var(--shadow-cover);
    }

    .detail-meta {
      min-width: 0;
      flex: 1;
    }

    .detail-kicker {
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-sub);
      margin-bottom: 4px;
    }

    .detail-title {
      font-size: 36px;
      font-weight: 900;
      letter-spacing: -0.03em;
      line-height: 1.08;
      margin-bottom: 8px;
    }

    .detail-sub {
      font-size: 13px;
      color: var(--text-sub);
      margin-bottom: 16px;
      max-width: 68ch;
      line-height: 1.45;
    }

    .detail-actions {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }

    /* Clean Borderless Track Rows (00:10 & 00:13) */
    .track-list {
      display: flex;
      flex-direction: column;
      gap: 3px;
    }

    .track-row {
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 7px 10px;
      border-radius: 8px;
      transition: background 0.14s ease;
    }

    .track-row:hover {
      background: var(--surface-frosted);
    }

    .track-row.playing {
      background: var(--surface-active);
    }

    .track-row-main {
      flex: 1;
      min-width: 0;
      display: grid;
      grid-template-columns: 28px 42px minmax(0, 1.4fr) minmax(0, 1fr) 52px;
      align-items: center;
      gap: 12px;
      text-align: left;
    }

    .track-idx {
      font-size: 12.5px;
      font-weight: 600;
      color: var(--text-muted);
      text-align: center;
      font-variant-numeric: tabular-nums;
    }

    .track-row.playing .track-idx {
      color: var(--text-main);
    }

    .track-thumb {
      width: 40px;
      height: 40px;
      border-radius: 5px;
      overflow: hidden;
      flex-shrink: 0;
    }

    .track-titles {
      min-width: 0;
    }

    .track-name {
      font-size: 13.5px;
      font-weight: 700;
      color: var(--text-main);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .track-artist {
      font-size: 12px;
      color: var(--text-sub);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      margin-top: 2px;
    }

    .track-album {
      font-size: 12.5px;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .track-dur {
      font-size: 12.5px;
      color: var(--text-sub);
      text-align: right;
      font-variant-numeric: tabular-nums;
    }

    .like-btn {
      width: 32px;
      height: 32px;
      border-radius: 50%;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: var(--text-muted);
      font-size: 15px;
      flex-shrink: 0;
      transition: transform 0.14s ease, color 0.14s ease, background 0.14s ease;
    }

    .like-btn:hover {
      background: var(--surface-frosted);
      color: var(--text-main);
    }

    .like-btn.liked {
      color: var(--coral);
    }

    /* Explore / Overview Genre Pills */
    .genres-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(170px, 1fr));
      gap: 10px;
      margin-bottom: 24px;
    }

    .genre-pill {
      height: 44px;
      padding: 0 14px;
      border-radius: 8px;
      background: var(--surface-frosted);
      border: 1px solid var(--border-hairline);
      border-left: 3px solid var(--genre-color, #4FA3A5);
      text-align: left;
      font-size: 13px;
      font-weight: 600;
      color: var(--text-main);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      transition: background 0.15s ease;
    }

    .genre-pill:hover {
      background: var(--surface-frosted-hover);
    }

    /* Settings View (matches 00:27-00:55) */
    .settings-shell {
      display: grid;
      grid-template-columns: 200px minmax(0, 740px);
      gap: 32px;
      padding-top: 8px;
    }

    .settings-nav {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }

    .settings-title-main {
      font-size: 28px;
      font-weight: 800;
      letter-spacing: -0.02em;
      margin-bottom: 16px;
    }

    .settings-cat-btn {
      padding: 9px 12px;
      border-radius: 9px;
      text-align: left;
      font-size: 13.5px;
      font-weight: 600;
      color: var(--text-sub);
      transition: background 0.14s ease, color 0.14s ease;
    }

    .settings-cat-btn:hover {
      background: var(--surface-frosted);
      color: var(--text-main);
    }

    .settings-cat-btn.active {
      background: var(--surface-active);
      color: var(--text-main);
    }

    .settings-group-title {
      font-size: 17px;
      font-weight: 700;
      margin-bottom: 12px;
    }

    .settings-card {
      background: var(--surface-card-group);
      border: 1px solid var(--border-hairline);
      border-radius: 14px;
      padding: 4px 18px;
      margin-bottom: 22px;
    }

    .setting-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 20px;
      padding: 14px 0;
      border-bottom: 1px solid var(--border-hairline);
    }

    .setting-row:last-child {
      border-bottom: none;
    }

    .setting-label {
      font-size: 13.5px;
      font-weight: 600;
      color: var(--text-main);
    }

    .setting-desc {
      font-size: 12px;
      color: var(--text-sub);
      margin-top: 3px;
      line-height: 1.4;
    }

    /* Coral Toggle Switch (matches 00:28-00:37) */
    .toggle-switch {
      width: 42px;
      height: 24px;
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.18);
      position: relative;
      flex-shrink: 0;
      transition: background 0.18s ease;
    }

    body.light-theme .toggle-switch {
      background: rgba(16, 18, 22, 0.20);
    }

    .toggle-switch.on {
      background: var(--coral);
    }

    .toggle-knob {
      position: absolute;
      top: 3px;
      left: 3px;
      width: 18px;
      height: 18px;
      border-radius: 50%;
      background: #FFFFFF;
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.32);
      transition: transform 0.18s ease;
    }

    .toggle-switch.on .toggle-knob {
      transform: translateX(18px);
    }

    /* Full Now Playing + Synced Lyrics View (00:03 & 00:58) */
    .now-playing-overlay {
      position: absolute;
      inset: 0;
      z-index: 30;
      display: none;
      flex-direction: column;
      padding: 18px 44px 28px;
      background:
        radial-gradient(ellipse 90% 80% at 35% 38%, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.85), transparent 74%),
        linear-gradient(180deg, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.42) 0%, rgba(8, 10, 13, 0.96) 92%);
      backdrop-filter: blur(28px);
    }

    body.light-theme .now-playing-overlay {
      background:
        radial-gradient(ellipse 90% 80% at 35% 38%, rgba(var(--ambient-r), var(--ambient-g), var(--ambient-b), 0.24), transparent 74%),
        linear-gradient(180deg, rgba(243, 245, 248, 0.92) 0%, #F3F5F8 92%);
    }

    .now-playing-overlay.open {
      display: flex;
    }

    .np-top-controls {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 18px;
    }

    .np-body-split {
      flex: 1;
      min-height: 0;
      display: grid;
      grid-template-columns: minmax(280px, 400px) minmax(0, 1fr);
      align-items: center;
      gap: 64px;
      max-width: 1120px;
      width: 100%;
      margin: 0 auto;
    }

    .np-body-centered {
      flex: 1;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: left;
    }

    .np-cover-large {
      width: 100%;
      max-width: 360px;
      aspect-ratio: 1 / 1;
      border-radius: 14px;
      overflow: hidden;
      box-shadow: var(--shadow-cover);
    }

    .np-info-row {
      margin-top: 18px;
      width: 100%;
      max-width: 360px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .np-track-title {
      font-size: 22px;
      font-weight: 800;
      letter-spacing: -0.02em;
    }

    .np-track-artist {
      font-size: 14px;
      color: var(--text-sub);
      margin-top: 2px;
    }

    .np-lyrics-box {
      max-height: 100%;
      overflow-y: auto;
      padding: 12px 0;
      display: flex;
      flex-direction: column;
      gap: 18px;
      scrollbar-width: none;
    }

    .np-lyrics-box::-webkit-scrollbar {
      display: none;
    }

    .lyric-line {
      font-size: 28px;
      font-weight: 800;
      line-height: 1.28;
      letter-spacing: -0.02em;
      color: var(--text-muted);
      transition: color 0.2s ease, transform 0.2s ease;
    }

    .lyric-line.active {
      color: var(--text-main);
    }

    .lyric-adlib {
      font-size: 18px;
      font-weight: 600;
      color: var(--text-muted);
      margin-top: -10px;
    }

    /* Compact Aurora Bottom-Left Cover Popup (preserved Aurora signature feature) */
    .compact-cover-popup {
      position: fixed;
      left: 20px;
      bottom: 92px;
      width: 176px;
      height: 176px;
      border-radius: 14px;
      overflow: hidden;
      z-index: 45;
      box-shadow: 0 18px 42px rgba(0, 0, 0, 0.56);
      border: 1px solid rgba(255, 255, 255, 0.14);
      transform-origin: bottom left;
      transform: translateY(72px) scale(0.28);
      opacity: 0;
      pointer-events: none;
      transition: transform 0.2s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.16s ease;
    }

    .compact-cover-popup.open {
      transform: translateY(0) scale(1);
      opacity: 1;
      pointer-events: auto;
    }

    .compact-cover-popup-hint {
      position: absolute;
      left: 8px;
      right: 8px;
      bottom: 8px;
      padding: 5px 8px;
      border-radius: 8px;
      background: rgba(8, 10, 14, 0.72);
      color: #FFFFFF;
      font-size: 11px;
      font-weight: 600;
      text-align: center;
      backdrop-filter: blur(8px);
    }

    /* Flush Bottom Player Bar */
    .player-bar {
      height: 78px;
      flex-shrink: 0;
      background: var(--bg-bar);
      border-top: 1px solid var(--border-hairline);
      backdrop-filter: blur(24px);
      -webkit-backdrop-filter: blur(24px);
      padding: 0 20px;
      display: grid;
      grid-template-columns: minmax(220px, 320px) minmax(0, 1fr) minmax(200px, 280px);
      align-items: center;
      gap: 16px;
      z-index: 40;
    }

    .bar-left {
      display: flex;
      align-items: center;
      gap: 12px;
      min-width: 0;
    }

    .bar-cover-btn {
      width: 48px;
      height: 48px;
      border-radius: 7px;
      overflow: hidden;
      flex-shrink: 0;
      position: relative;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.35);
      transition: transform 0.16s ease;
    }

    .bar-cover-btn:hover {
      transform: scale(1.05);
    }

    .bar-meta {
      min-width: 0;
    }

    .bar-title {
      font-size: 13.5px;
      font-weight: 700;
      color: var(--text-main);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .bar-artist-btn {
      font-size: 12px;
      color: var(--text-sub);
      margin-top: 2px;
      text-align: left;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 100%;
    }

    .bar-artist-btn:hover {
      color: var(--text-main);
      text-decoration: underline;
    }

    .bar-center {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 6px;
      max-width: 560px;
      width: 100%;
      justify-self: center;
    }

    .transport-row {
      display: flex;
      align-items: center;
      gap: 14px;
    }

    .transport-icon-btn {
      width: 30px;
      height: 30px;
      border-radius: 50%;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      color: var(--text-sub);
      font-size: 14px;
      transition: background 0.14s ease, color 0.14s ease;
    }

    .transport-icon-btn:hover,
    .transport-icon-btn.active {
      color: var(--text-main);
      background: var(--surface-frosted);
    }

    .play-circle-btn {
      width: 38px;
      height: 38px;
      border-radius: 50%;
      background: var(--cta-bg);
      color: var(--cta-fg);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 14px;
      box-shadow: 0 4px 14px rgba(0, 0, 0, 0.34);
      transition: transform 0.14s ease, background 0.14s ease;
    }

    .play-circle-btn:hover {
      transform: scale(1.06);
      background: var(--cta-hover);
    }

    .progress-row {
      width: 100%;
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 11px;
      color: var(--text-muted);
      font-variant-numeric: tabular-nums;
    }

    input[type="range"] {
      -webkit-appearance: none;
      appearance: none;
      height: 4px;
      border-radius: 999px;
      background: var(--slider-track);
      outline: none;
      cursor: pointer;
      flex: 1;
    }

    input[type="range"]::-webkit-slider-thumb {
      -webkit-appearance: none;
      width: 11px;
      height: 11px;
      border-radius: 50%;
      background: var(--slider-fill);
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.45);
      cursor: pointer;
    }

    .bar-right {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 8px;
    }

    .volume-slider {
      max-width: 96px;
    }
  </style>
</head>
<body>
  <div class="workspace">
    <!-- Translucent Left Sidebar -->
    <aside class="sidebar">
      <div class="brand-row">
        <div class="brand-logo"><img src="/api/app-icon.png" alt="Aurora" /></div>
        <span class="brand-name">Aurora</span>
      </div>

      <nav aria-label="Основная навигация">
        <button type="button" class="nav-btn active" data-tab="home" onclick="switchView('home')">
          <span class="nav-icon">⌂</span>
          <span>Главная</span>
        </button>
        <button type="button" class="nav-btn" data-tab="explore" onclick="switchView('explore')">
          <span class="nav-icon">◎</span>
          <span>Обзор</span>
        </button>
        <button type="button" class="nav-btn" data-tab="library" onclick="switchView('library')">
          <span class="nav-icon">▤</span>
          <span>Медиатека</span>
        </button>
        <button type="button" class="nav-btn" data-tab="likes" onclick="switchPlaylist('liked-music')">
          <span class="nav-icon">♥</span>
          <span>Любимые треки</span>
        </button>
      </nav>

      <div class="sidebar-divider"></div>
      <div class="sidebar-section-label">Плейлисты</div>

      <div class="sidebar-playlists" id="sidebarPlaylists"></div>

      <div class="sidebar-footer">
        <button type="button" class="sidebar-update-btn" id="sidebarUpdateBtn" onclick="toggleUpdateToast()">
          <span class="update-dot" id="updateDot"></span>
          <span id="sidebarUpdateText">Обновить до v0.3.0</span>
        </button>
        <button type="button" class="nav-btn" data-tab="settings" onclick="switchView('settings')">
          <span class="nav-icon">⚙</span>
          <span>Настройки</span>
        </button>
      </div>
    </aside>

    <!-- Main Workspace Stack -->
    <main class="main-stack">
      <header class="topbar">
        <div class="topbar-left">
          <button type="button" class="circle-nav-btn" aria-label="Назад" onclick="goBack()">‹</button>
          <button type="button" class="circle-nav-btn" aria-label="Вперёд" onclick="goForward()">›</button>
          <div class="search-pill">
            <span style="color:var(--text-muted);font-size:13px;" aria-hidden="true">⌕</span>
            <input type="text" id="searchInput" aria-label="Поиск песен, альбомов и исполнителей" placeholder="Поиск песен, альбомов и исполнителей" oninput="onSearchInput()" />
          </div>
        </div>
        <div class="topbar-right">
          <button type="button" class="frosted-pill-btn" onclick="toggleCompactCover()" title="Компактное окно обложки">⤢ Обложка</button>
          <button type="button" class="frosted-pill-btn" id="themeToggleBtn" onclick="toggleTheme()">☀ Светлая</button>
          <button type="button" class="avatar-btn" aria-label="Профиль и настройки" onclick="switchView('settings')">A</button>
        </div>
      </header>

      <!-- Compact Dismissible GitHub Update Bar -->
      <div class="update-toast" id="updateToast" role="status">
        <div style="min-width:0;">
          <div id="updateTitle" style="font-size:13px;font-weight:700;">Доступна новая версия v0.3.0 на GitHub</div>
          <div id="updateSub" style="font-size:11.5px;color:var(--text-sub);margin-top:2px;">Свежая сборка AuroraMusicPlayer готова к установке без потери треков.</div>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
          <button type="button" class="cta-white-pill" id="installUpdateBtn" onclick="applyDemoUpdate()">Скачать и обновить</button>
          <button type="button" class="frosted-pill-btn" onclick="toggleUpdateToast(false)" aria-label="Скрыть">✕</button>
        </div>
      </div>

      <div class="view-scroll" id="viewContent"></div>

      <!-- Full Cover + Synced Lyrics View (00:03 & 00:58) -->
      <section class="now-playing-overlay" id="nowPlayingOverlay" aria-label="Экран воспроизведения и текста">
        <div class="np-top-controls">
          <button type="button" class="frosted-pill-btn" onclick="closeNowPlaying()">✕ Свернуть</button>
          <div style="display:flex;align-items:center;gap:8px;">
            <button type="button" class="frosted-pill-btn" onclick="toggleCompactCover()">⤢ Мини-обложка</button>
          </div>
        </div>
        <div id="nowPlayingBody" style="flex:1;min-height:0;display:flex;"></div>
      </section>
    </main>
  </div>

  <!-- Aurora Compact Bottom-Left Expanding Cover Popup -->
  <button type="button" class="compact-cover-popup" id="compactCoverPopup" onclick="toggleCompactCover(false)" aria-label="Свернуть мини-обложку">
    <div id="compactCoverArt" style="width:100%;height:100%;"></div>
    <div class="compact-cover-popup-hint">Нажмите, чтобы свернуть</div>
  </button>

  <!-- Flush Bottom Player Bar -->
  <footer class="player-bar">
    <div class="bar-left">
      <button type="button" class="bar-cover-btn" id="barCoverBtn" onclick="toggleNowPlaying()" aria-label="Открыть экран трека и текста">
        <div id="barCoverArt" style="width:100%;height:100%;"></div>
      </button>
      <div class="bar-meta">
        <div class="bar-title" id="barTitle">005</div>
        <button type="button" class="bar-artist-btn" id="barArtist" onclick="openArtist('BAKGROUND')">BAKGROUND</button>
      </div>
      <button type="button" class="like-btn liked" id="barLikeBtn" onclick="toggleCurrentLike()" aria-label="Нравится">♥</button>
    </div>

    <div class="bar-center">
      <div class="transport-row">
        <button type="button" class="transport-icon-btn" id="shuffleBtn" onclick="toggleShuffle()" aria-label="Перемешать">⇄</button>
        <button type="button" class="transport-icon-btn" onclick="prevTrack()" aria-label="Предыдущий трек">⏮</button>
        <button type="button" class="play-circle-btn" id="playBtn" onclick="togglePlay()" aria-label="Воспроизвести или пауза">▶</button>
        <button type="button" class="transport-icon-btn" onclick="nextTrack()" aria-label="Следующий трек">⏭</button>
        <button type="button" class="transport-icon-btn" id="repeatBtn" onclick="toggleRepeat()" aria-label="Повтор">↻</button>
      </div>
      <div class="progress-row">
        <span id="curTime">0:31</span>
        <input type="range" id="seekSlider" min="0" max="100" value="18" aria-label="Позиция трека" oninput="onSeek(this.value)" />
        <span id="totalTime">3:07</span>
      </div>
    </div>

    <div class="bar-right">
      <button type="button" class="transport-icon-btn" onclick="toggleNowPlaying()" aria-label="Текст песни" title="Текст песни">❝</button>
      <button type="button" class="transport-icon-btn" onclick="toggleCompactCover()" aria-label="Компактная обложка" title="Компактная обложка">⤢</button>
      <span style="font-size:13px;color:var(--text-sub);" aria-hidden="true">🔊</span>
      <input type="range" class="volume-slider" id="volumeSlider" min="0" max="100" value="82" aria-label="Громкость" oninput="syncRangeFill(this)" />
    </div>
  </footer>

  <script>
    function coverSvg(kind) {
      if (kind === "sunburst") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <rect width="200" height="200" fill="#050709"/>
          <g transform="translate(100,100)">
            ${Array.from({length: 10}, (_, i) => {
              const deg = i * 36;
              const col = i < 4 ? "#FFFFFF" : (i < 7 ? "#8FAAB0" : "#2D4C52");
              return `<rect x="-7" y="-76" width="14" height="44" rx="2" fill="${col}" transform="rotate(${deg})"/>`;
            }).join("")}
          </g>
        </svg>`;
      }
      if (kind === "ctsv") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="cg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#6B4230"/>
              <stop offset="55%" stop-color="#3A261E"/>
              <stop offset="100%" stop-color="#171211"/>
            </linearGradient>
          </defs>
          <rect width="200" height="200" fill="url(#cg)"/>
          <ellipse cx="105" cy="126" rx="76" ry="26" fill="#C7C2BD" opacity="0.88"/>
          <path d="M36 126 Q72 88 124 94 L168 118 L164 136 L34 136 Z" fill="#231D1B"/>
          <rect x="44" y="122" width="114" height="10" rx="5" fill="#D8D2CA"/>
          <circle cx="62" cy="136" r="14" fill="#121010" stroke="#A8A19A" stroke-width="3"/>
          <circle cx="142" cy="136" r="14" fill="#121010" stroke="#A8A19A" stroke-width="3"/>
          <text x="16" y="34" fill="#FFFFFF" font-size="14" font-weight="800" font-family="sans-serif">osamason</text>
          <text x="16" y="72" fill="#FFFFFF" font-size="22" font-weight="900" font-family="sans-serif">CTS-V</text>
        </svg>`;
      }
      if (kind === "liked") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#2563EB"/>
              <stop offset="100%" stop-color="#1D4ED8"/>
            </linearGradient>
          </defs>
          <rect width="200" height="200" fill="url(#lg)"/>
          <path d="M74 96h-16c-4 0-7 3-7 7v41c0 4 3 7 7 7h16V96zm12 55h42c5 0 9-3 10-8l8-32c2-7-3-13-10-13h-27l5-24c1-6-3-11-9-11h-2l-17 33v55z" fill="#FFFFFF"/>
        </svg>`;
      }
      if (kind === "mix4") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <rect width="100" height="100" fill="#5A3038"/>
          <rect x="100" width="100" height="100" fill="#2A4458"/>
          <rect y="100" width="100" height="100" fill="#18222C"/>
          <rect x="100" y="100" width="100" height="100" fill="#4E3829"/>
          <circle cx="50" cy="50" r="24" fill="#D8B4A0" opacity="0.7"/>
          <circle cx="150" cy="50" r="24" fill="#7FB5D8" opacity="0.65"/>
          <rect x="26" y="126" width="48" height="48" rx="8" fill="#FFFFFF" opacity="0.22"/>
          <polygon points="150,120 176,174 124,174" fill="#D89460" opacity="0.75"/>
        </svg>`;
      }
      if (kind === "mix2") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <rect width="100" height="100" fill="#6E3B78"/>
          <rect x="100" width="100" height="100" fill="#246A6E"/>
          <rect y="100" width="100" height="100" fill="#1D2B44"/>
          <rect x="100" y="100" width="100" height="100" fill="#7A323A"/>
          <circle cx="100" cy="100" r="36" fill="rgba(255,255,255,0.16)"/>
        </svg>`;
      }
      if (kind === "mix3") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <rect width="100" height="100" fill="#8B1E24"/>
          <rect x="100" width="100" height="100" fill="#19191E"/>
          <rect y="100" width="100" height="100" fill="#2C4E78"/>
          <rect x="100" y="100" width="100" height="100" fill="#1F6F54"/>
          <circle cx="50" cy="50" r="22" fill="#F4C77A" opacity="0.8"/>
          <circle cx="150" cy="150" r="22" fill="#9CE0C2" opacity="0.75"/>
        </svg>`;
      }
      if (kind === "aurora") {
        return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="ag" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#22577A"/>
              <stop offset="100%" stop-color="#101824"/>
            </linearGradient>
          </defs>
          <rect width="200" height="200" fill="url(#ag)"/>
          <circle cx="100" cy="100" r="54" fill="none" stroke="rgba(255,255,255,0.65)" stroke-width="5"/>
          <polygon points="88,74 134,100 88,126" fill="#FFFFFF"/>
        </svg>`;
      }
      return `<svg viewBox="0 0 200 200" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <linearGradient id="dg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#374B6E"/>
            <stop offset="100%" stop-color="#141923"/>
          </linearGradient>
        </defs>
        <rect width="200" height="200" fill="url(#dg)"/>
        <circle cx="100" cy="100" r="46" fill="rgba(255,255,255,0.12)"/>
      </svg>`;
    }

    const TRACKS = [
      {
        id: "005",
        title: "005",
        artist: "BAKGROUND",
        album: "Schway City",
        plays: "1,4 млн прослушиваний",
        duration: "3:07",
        seconds: 187,
        cover: "sunburst",
        ambient: [22, 98, 100],
        mood: "Заряд энергии",
        playlist: "liked-music",
        liked: true,
        lyrics: []
      },
      {
        id: "ctsv",
        title: "cts-v",
        artist: "OsamaSon",
        album: "cts-v",
        plays: "1,1 млн прослушиваний",
        duration: "2:00",
        seconds: 120,
        cover: "ctsv",
        ambient: [86, 56, 40],
        mood: "Заряд энергии",
        playlist: "mix4",
        liked: true,
        lyrics: [
          { text: "Bitch, why that door punched in?", adlib: "(Yeah)" },
          { text: "W-why is your ho dick jumping?", adlib: "" },
          { text: "I got hella racks touchin'", adlib: "(Bee)" },
          { text: "Boy, you broke, you don't touch nothing", adlib: "(Yeah)", active: true },
          { text: "I'm whippin' that bih' like Cullin'", adlib: "(Yeah)" },
          { text: "My slime blood like he my cousin", adlib: "" },
          { text: "I got a Glock 45, not tusslin'", adlib: "(Oh, no)" }
        ]
      },
      {
        id: "werkin",
        title: "Werkin",
        artist: "OsamaSon",
        album: "Osama Season",
        plays: "1,7 млн прослушиваний",
        duration: "2:14",
        seconds: 134,
        cover: "ctsv",
        ambient: [78, 52, 38],
        mood: "Тренировка",
        playlist: "mix4",
        liked: false,
        lyrics: [
          { text: "All night we werkin', never slow down", adlib: "" },
          { text: "Lights on the dash in a quiet town", adlib: "(Yeah)", active: true },
          { text: "Bass in the trunk, let the sub resound", adlib: "" }
        ]
      },
      {
        id: "ending",
        title: "Ending Scene",
        artist: "TEKKEN Project",
        album: "TEKKEN 4 Soundtrack",
        plays: "840 тыс. прослушиваний",
        duration: "1:11",
        seconds: 71,
        cover: "aurora",
        ambient: [36, 74, 112],
        mood: "Концентрация",
        playlist: "liked-music",
        liked: true,
        lyrics: []
      },
      {
        id: "lovehate",
        title: "love hate",
        artist: "xaviersobased",
        album: "with 2",
        plays: "920 тыс. прослушиваний",
        duration: "1:57",
        seconds: 117,
        cover: "mix2",
        ambient: [94, 52, 84],
        mood: "В дороге",
        playlist: "mix2",
        liked: true,
        lyrics: []
      },
      {
        id: "midnight",
        title: "Midnight City Lights",
        artist: "Aurora Synth",
        album: "Ночной драйв",
        plays: "680 тыс. прослушиваний",
        duration: "3:42",
        seconds: 222,
        cover: "mix3",
        ambient: [32, 92, 76],
        mood: "Расслабление",
        playlist: "mix3",
        liked: true,
        lyrics: [
          { text: "Neon reflections on rain-soaked glass", adlib: "" },
          { text: "Highway silhouettes quietly pass", adlib: "", active: true },
          { text: "Stay on the frequency until dawn", adlib: "" }
        ]
      },
      {
        id: "opium",
        title: "Opium Dreams",
        artist: "Yung Lean, Bladee",
        album: "mix2",
        plays: "2,3 млн прослушиваний",
        duration: "3:15",
        seconds: 195,
        cover: "mix2",
        ambient: [58, 66, 108],
        mood: "Вечеринка",
        playlist: "mix2",
        liked: false,
        lyrics: []
      },
      {
        id: "redo",
        title: "REDO (feat. polnalyubvi)",
        artist: "SEREGA PIRAT",
        album: "REDO",
        plays: "1,2 млн прослушиваний",
        duration: "3:04",
        seconds: 184,
        cover: "default",
        ambient: [46, 68, 104],
        mood: "Грусть",
        playlist: "liked-music",
        liked: true,
        lyrics: []
      },
      {
        id: "nugget",
        title: "Nugget",
        artist: "osquinn",
        album: "Nugget",
        plays: "510 тыс. прослушиваний",
        duration: "1:33",
        seconds: 93,
        cover: "mix4",
        ambient: [64, 78, 54],
        mood: "Хорошее настроение",
        playlist: "mix4",
        liked: false,
        lyrics: []
      }
    ];

    const PLAYLISTS = [
      {
        id: "liked-music",
        name: "Liked Music",
        sub: "321 Г · 6 треков",
        desc: "Только понравившиеся треки из вашей медиатеки и YouTube Music.",
        cover: "liked",
        ambient: [32, 78, 148]
      },
      {
        id: "mix4",
        name: "mix4",
        sub: "321 Г · 156 треков",
        desc: "Ежедневная подборка энергичных треков и свежих релизов.",
        cover: "mix4",
        ambient: [84, 54, 42]
      },
      {
        id: "mix2",
        name: "mix2",
        sub: "321 Г · 345 треков",
        desc: "Вечерние миксы и электронная классика из вашей истории.",
        cover: "mix2",
        ambient: [76, 48, 86]
      },
      {
        id: "mix3",
        name: "mix3",
        sub: "321 Г · 500 треков",
        desc: "Глубокий атмосферный звук для ночных поездок и фокуса.",
        cover: "mix3",
        ambient: [28, 92, 74]
      },
      {
        id: "aurora-radio",
        name: "Ночной драйв",
        sub: "Aurora Mix · 42 трека",
        desc: "Синтвейв и атмосферные саундтреки с плавным переходом.",
        cover: "aurora",
        ambient: [22, 98, 100]
      }
    ];

    const MOODS = [
      "Все",
      "Заряд энергии",
      "Расслабление",
      "В дороге",
      "Вечеринка",
      "Романтика",
      "Грусть",
      "Хорошее настроение",
      "Тренировка",
      "Концентрация"
    ];

    const GENRES = [
      { name: "Афро-музыка", color: "#E58B3C" },
      { name: "Хип-хоп", color: "#E54B52" },
      { name: "Танцевальная и электронная", color: "#3CB4AC" },
      { name: "Инди и альтернатива", color: "#6F88D8" },
      { name: "Саундтреки и мюзиклы", color: "#D4A448" },
      { name: "Джаз", color: "#8B6CD9" },
      { name: "Пост-музыка", color: "#58A47C" },
      { name: "Russian hip-hop", color: "#C95D78" }
    ];

    const SETTINGS_CATS = [
      { id: "playback", label: "Воспроизведение" },
      { id: "lyrics", label: "Тексты песен" },
      { id: "appearance", label: "Внешний вид" },
      { id: "network", label: "Сеть и обход" },
      { id: "about", label: "О приложении" }
    ];

    const state = {
      view: "home",
      history: ["home"],
      historyIdx: 0,
      selectedMood: "Все",
      selectedPlaylistId: "liked-music",
      selectedArtist: "OsamaSon",
      settingsCat: "playback",
      currentTrackId: "005",
      isPlaying: false,
      shuffle: false,
      repeat: false,
      nowPlayingOpen: false,
      compactCoverOpen: false,
      search: "",
      toggles: {
        autoplay: true,
        smartShuffle: false,
        gapless: true,
        crossfade: false,
        ambientBg: true,
        syncedLyrics: true,
        dpiBypass: true,
        autoFailover: true,
        autoUpdate: true
      }
    };

    function getCurrentTrack() {
      return TRACKS.find(t => t.id === state.currentTrackId) || TRACKS[0];
    }

    function applyAmbientFromTrack(track) {
      if (!state.toggles.ambientBg) {
        document.documentElement.style.setProperty("--ambient-r", 22);
        document.documentElement.style.setProperty("--ambient-g", 26);
        document.documentElement.style.setProperty("--ambient-b", 32);
        return;
      }
      const [r, g, b] = track.ambient || [22, 98, 100];
      document.documentElement.style.setProperty("--ambient-r", r);
      document.documentElement.style.setProperty("--ambient-g", g);
      document.documentElement.style.setProperty("--ambient-b", b);
    }

    function syncRangeFill(input) {
      const min = Number(input.min || 0);
      const max = Number(input.max || 100);
      const val = Number(input.value || 0);
      const pct = ((val - min) / (max - min)) * 100;
      input.style.background = `linear-gradient(90deg, var(--slider-fill) ${pct}%, var(--slider-track) ${pct}%)`;
    }

    function syncPlayerBar() {
      const t = getCurrentTrack();
      applyAmbientFromTrack(t);
      document.getElementById("barCoverArt").innerHTML = coverSvg(t.cover);
      document.getElementById("compactCoverArt").innerHTML = coverSvg(t.cover);
      document.getElementById("barTitle").textContent = t.title;
      document.getElementById("barArtist").textContent = t.artist;
      document.getElementById("barArtist").onclick = () => openArtist(t.artist);
      document.getElementById("totalTime").textContent = t.duration;
      const likeBtn = document.getElementById("barLikeBtn");
      likeBtn.classList.toggle("liked", !!t.liked);
      document.getElementById("playBtn").textContent = state.isPlaying ? "⏸" : "▶";
      document.getElementById("shuffleBtn").classList.toggle("active", state.shuffle);
      document.getElementById("repeatBtn").classList.toggle("active", state.repeat);
      syncRangeFill(document.getElementById("seekSlider"));
      syncRangeFill(document.getElementById("volumeSlider"));
      if (state.nowPlayingOpen) renderNowPlaying();
    }

    function renderSidebarPlaylists() {
      const container = document.getElementById("sidebarPlaylists");
      container.innerHTML = PLAYLISTS.map(pl => {
        const active = (state.view === "playlist" && state.selectedPlaylistId === pl.id) ? "active" : "";
        return `
          <button type="button" class="sidebar-pl-btn ${active}" onclick="switchPlaylist('${pl.id}')">
            <div class="sidebar-pl-thumb">${coverSvg(pl.cover)}</div>
            <div class="sidebar-pl-meta">
              <div class="sidebar-pl-name">${pl.name}</div>
              <div class="sidebar-pl-sub">${pl.sub}</div>
            </div>
          </button>
        `;
      }).join("");
    }

    function setActiveNav() {
      document.querySelectorAll(".sidebar .nav-btn").forEach(btn => {
        const tab = btn.getAttribute("data-tab");
        const isMatch = tab === state.view || (tab === "likes" && state.view === "playlist" && state.selectedPlaylistId === "liked-music");
        btn.classList.toggle("active", isMatch);
      });
      renderSidebarPlaylists();
    }

    function pushHistory(target) {
      state.history = state.history.slice(0, state.historyIdx + 1);
      state.history.push(target);
      state.historyIdx = state.history.length - 1;
    }

    function switchView(viewName, record = true) {
      state.view = viewName;
      state.nowPlayingOpen = false;
      document.getElementById("nowPlayingOverlay").classList.remove("open");
      if (record) pushHistory(viewName);
      setActiveNav();
      renderView();
    }

    function switchPlaylist(playlistId, record = true) {
      state.selectedPlaylistId = playlistId;
      state.view = "playlist";
      state.nowPlayingOpen = false;
      document.getElementById("nowPlayingOverlay").classList.remove("open");
      if (record) pushHistory("playlist:" + playlistId);
      setActiveNav();
      renderView();
    }

    function openArtist(artistName, record = true) {
      state.selectedArtist = artistName;
      state.view = "artist";
      state.nowPlayingOpen = false;
      document.getElementById("nowPlayingOverlay").classList.remove("open");
      if (record) pushHistory("artist:" + artistName);
      setActiveNav();
      renderView();
    }

    function goBack() {
      if (state.historyIdx <= 0) return;
      state.historyIdx -= 1;
      restoreHistoryEntry(state.history[state.historyIdx]);
    }

    function goForward() {
      if (state.historyIdx >= state.history.length - 1) return;
      state.historyIdx += 1;
      restoreHistoryEntry(state.history[state.historyIdx]);
    }

    function restoreHistoryEntry(entry) {
      if (entry.startsWith("playlist:")) {
        switchPlaylist(entry.slice(9), false);
      } else if (entry.startsWith("artist:")) {
        openArtist(entry.slice(7), false);
      } else {
        switchView(entry, false);
      }
    }

    function selectTrack(trackId) {
      state.currentTrackId = trackId;
      state.isPlaying = true;
      syncPlayerBar();
      renderView();
    }

    function togglePlay() {
      state.isPlaying = !state.isPlaying;
      syncPlayerBar();
      renderView();
    }

    function prevTrack() {
      const idx = TRACKS.findIndex(t => t.id === state.currentTrackId);
      const next = TRACKS[(idx - 1 + TRACKS.length) % TRACKS.length];
      selectTrack(next.id);
    }

    function nextTrack() {
      const idx = TRACKS.findIndex(t => t.id === state.currentTrackId);
      const next = TRACKS[(idx + 1) % TRACKS.length];
      selectTrack(next.id);
    }

    function toggleCurrentLike() {
      const t = getCurrentTrack();
      t.liked = !t.liked;
      syncPlayerBar();
      renderView();
    }

    function toggleTrackLike(trackId) {
      const t = TRACKS.find(x => x.id === trackId);
      if (!t) return;
      t.liked = !t.liked;
      syncPlayerBar();
      renderView();
    }

    function toggleShuffle() {
      state.shuffle = !state.shuffle;
      syncPlayerBar();
    }

    function toggleRepeat() {
      state.repeat = !state.repeat;
      syncPlayerBar();
    }

    function onSeek(val) {
      const t = getCurrentTrack();
      const sec = Math.floor((Number(val) / 100) * t.seconds);
      const m = Math.floor(sec / 60);
      const s = String(sec % 60).padStart(2, "0");
      document.getElementById("curTime").textContent = `${m}:${s}`;
      syncRangeFill(document.getElementById("seekSlider"));
    }

    function setMood(mood) {
      state.selectedMood = mood;
      renderView();
    }

    function onSearchInput() {
      state.search = document.getElementById("searchInput").value.trim().toLowerCase();
      renderView();
    }

    function toggleNowPlaying(force) {
      state.nowPlayingOpen = typeof force === "boolean" ? force : !state.nowPlayingOpen;
      const el = document.getElementById("nowPlayingOverlay");
      el.classList.toggle("open", state.nowPlayingOpen);
      if (state.nowPlayingOpen) renderNowPlaying();
    }

    function closeNowPlaying() {
      toggleNowPlaying(false);
    }

    function renderNowPlaying() {
      const t = getCurrentTrack();
      const host = document.getElementById("nowPlayingBody");
      const hasLyrics = t.lyrics && t.lyrics.length > 0;
      if (hasLyrics) {
        host.innerHTML = `
          <div class="np-body-split">
            <div>
              <div class="np-cover-large">${coverSvg(t.cover)}</div>
              <div class="np-info-row">
                <div>
                  <div class="np-track-title">${t.title}</div>
                  <div class="np-track-artist">${t.artist}</div>
                </div>
                <button type="button" class="like-btn ${t.liked ? "liked" : ""}" onclick="toggleCurrentLike()" aria-label="Нравится">♥</button>
              </div>
            </div>
            <div class="np-lyrics-box">
              ${t.lyrics.map(line => `
                <div>
                  <div class="lyric-line ${line.active ? "active" : ""}">${line.text}</div>
                  ${line.adlib ? `<div class="lyric-adlib">${line.adlib}</div>` : ""}
                </div>
              `).join("")}
            </div>
          </div>
        `;
      } else {
        host.innerHTML = `
          <div class="np-body-centered">
            <div class="np-cover-large" style="max-width:340px;">${coverSvg(t.cover)}</div>
            <div class="np-info-row" style="max-width:340px;">
              <div>
                <div class="np-track-title">${t.title}</div>
                <div class="np-track-artist">${t.artist}</div>
                <div style="font-size:12px;color:var(--text-muted);margin-top:4px;">Для этого трека нет текста</div>
              </div>
              <button type="button" class="like-btn ${t.liked ? "liked" : ""}" onclick="toggleCurrentLike()" aria-label="Нравится">♥</button>
            </div>
          </div>
        `;
      }
    }

    function toggleCompactCover(force) {
      state.compactCoverOpen = typeof force === "boolean" ? force : !state.compactCoverOpen;
      document.getElementById("compactCoverPopup").classList.toggle("open", state.compactCoverOpen);
    }

    function toggleTheme() {
      document.body.classList.toggle("light-theme");
      const light = document.body.classList.contains("light-theme");
      document.getElementById("themeToggleBtn").textContent = light ? "🌙 Тёмная" : "☀ Светлая";
      syncPlayerBar();
    }

    function toggleUpdateToast(force) {
      const toast = document.getElementById("updateToast");
      const show = typeof force === "boolean" ? force : !toast.classList.contains("visible");
      toast.classList.toggle("visible", show);
    }

    function applyDemoUpdate() {
      const btn = document.getElementById("installUpdateBtn");
      btn.textContent = "Обновлено ✓";
      document.getElementById("updateTitle").textContent = "Установлена актуальная версия v0.3.0";
      document.getElementById("updateSub").textContent = "Плеер обновлён из GitHub Releases без прерывания воспроизведения.";
      document.getElementById("sidebarUpdateText").textContent = "Версия v0.3.0 ✓";
      document.getElementById("updateDot").style.background = "#34D399";
    }

    function toggleSetting(key) {
      state.toggles[key] = !state.toggles[key];
      syncPlayerBar();
      renderView();
    }

    function filterTracks(list) {
      return list.filter(t => {
        if (state.view === "home" && state.selectedMood !== "Все" && t.mood !== state.selectedMood) {
          return false;
        }
        if (state.search) {
          const haystack = `${t.title} ${t.artist} ${t.album}`.toLowerCase();
          if (!haystack.includes(state.search)) return false;
        }
        return true;
      });
    }

    function renderTrackRows(list) {
      if (!list.length) {
        return `<div style="padding:22px 0;color:var(--text-sub);font-size:13.5px;">По вашему запросу треки не найдены.</div>`;
      }
      return `<div class="track-list">${list.map((t, idx) => {
        const playing = t.id === state.currentTrackId;
        return `
          <div class="track-row ${playing ? "playing" : ""}">
            <button type="button" class="track-row-main" onclick="selectTrack('${t.id}')">
              <span class="track-idx">${playing && state.isPlaying ? "▶" : idx + 1}</span>
              <span class="track-thumb">${coverSvg(t.cover)}</span>
              <span class="track-titles">
                <div class="track-name">${t.title}</div>
                <div class="track-artist">${t.artist}</div>
              </span>
              <span class="track-album">${t.album}</span>
              <span class="track-dur">${t.duration}</span>
            </button>
            <button type="button" class="like-btn ${t.liked ? "liked" : ""}" onclick="toggleTrackLike('${t.id}')" aria-label="Нравится ${t.title}">♥</button>
          </div>
        `;
      }).join("")}</div>`;
    }

    function renderPlaylistShelf(items) {
      return `<div class="shelf-grid">${items.map(pl => `
        <div class="album-tile">
          <button type="button" class="album-tile-btn" onclick="switchPlaylist('${pl.id}')">
            <div class="album-cover-box">${coverSvg(pl.cover)}</div>
            <div class="album-name">${pl.name}</div>
            <div class="album-sub">${pl.sub}</div>
          </button>
          <button type="button" class="tile-play-fab" onclick="playPlaylist('${pl.id}')" aria-label="Воспроизвести ${pl.name}">▶</button>
        </div>
      `).join("")}</div>`;
    }

    function playPlaylist(playlistId) {
      const first = TRACKS.find(t => t.playlist === playlistId) || TRACKS[0];
      selectTrack(first.id);
    }

    function renderView() {
      const host = document.getElementById("viewContent");
      if (state.view === "home") {
        const picks = filterTracks(TRACKS).slice(0, 9);
        host.innerHTML = `
          <div class="mood-chips" role="tablist" aria-label="Настроения">
            ${MOODS.map(m => `
              <button type="button" class="mood-chip ${state.selectedMood === m ? "active" : ""}" onclick="setMood('${m}')">${m}</button>
            `).join("")}
          </div>

          <div class="section-header">
            <h2 class="section-heading">Миксы треков</h2>
            <button type="button" class="section-link" onclick="selectTrack('${TRACKS[0].id}')">Слушать все</button>
          </div>

          <div class="quick-picks-grid">
            ${picks.map(t => {
              const playing = t.id === state.currentTrackId;
              return `
                <div class="quick-pick-item ${playing ? "playing" : ""}">
                  <button type="button" class="quick-pick-main" onclick="selectTrack('${t.id}')">
                    <span class="qp-thumb">${coverSvg(t.cover)}</span>
                    <span class="qp-meta">
                      <div class="qp-title">${t.title}</div>
                      <div class="qp-sub">${t.artist} · ${t.plays}</div>
                    </span>
                  </button>
                  <button type="button" class="like-btn ${t.liked ? "liked" : ""}" onclick="toggleTrackLike('${t.id}')" aria-label="Нравится ${t.title}">♥</button>
                </div>
              `;
            }).join("")}
          </div>

          <div class="section-header">
            <h2 class="section-heading">Из вашей медиатеки</h2>
            <button type="button" class="section-link" onclick="switchView('library')">Открыть все</button>
          </div>
          ${renderPlaylistShelf(PLAYLISTS)}

          <div class="section-header">
            <h2 class="section-heading">Недавние и популярные треки</h2>
          </div>
          ${renderTrackRows(filterTracks(TRACKS))}
        `;
        return;
      }

      if (state.view === "explore") {
        host.innerHTML = `
          <div class="section-header" style="margin-top:2px;">
            <h1 class="section-heading" style="font-size:28px;">Обзор</h1>
          </div>
          <div class="section-header">
            <h2 class="section-heading">Новые релизы и чарты</h2>
          </div>
          ${renderPlaylistShelf(PLAYLISTS.slice(1))}
          <div class="section-header">
            <h2 class="section-heading">Жанры</h2>
          </div>
          <div class="genres-grid">
            ${GENRES.map(g => `
              <button type="button" class="genre-pill" style="--genre-color:${g.color}" onclick="switchView('home')">${g.name}</button>
            `).join("")}
          </div>
        `;
        return;
      }

      if (state.view === "library") {
        host.innerHTML = `
          <div class="section-header" style="margin-top:2px;">
            <h1 class="section-heading" style="font-size:28px;">Медиатека</h1>
            <button type="button" class="cta-white-pill" onclick="playPlaylist('liked-music')">▶ Воспроизвести всё</button>
          </div>
          ${renderPlaylistShelf(PLAYLISTS)}
          <div class="section-header">
            <h2 class="section-heading">Все треки</h2>
          </div>
          ${renderTrackRows(filterTracks(TRACKS))}
        `;
        return;
      }

      if (state.view === "playlist") {
        const pl = PLAYLISTS.find(p => p.id === state.selectedPlaylistId) || PLAYLISTS[0];
        const tracks = filterTracks(
          pl.id === "liked-music" ? TRACKS.filter(t => t.liked) : TRACKS.filter(t => t.playlist === pl.id || pl.id === "aurora-radio")
        );
        host.innerHTML = `
          <div class="detail-hero">
            <div class="detail-cover">${coverSvg(pl.cover)}</div>
            <div class="detail-meta">
              <div class="detail-kicker">плейлист</div>
              <h1 class="detail-title">${pl.name}</h1>
              <div class="detail-sub">${pl.sub} — ${pl.desc}</div>
              <div class="detail-actions">
                <button type="button" class="cta-white-pill" onclick="playPlaylist('${pl.id}')">▶ Воспроизвести</button>
                <button type="button" class="frosted-pill-btn" onclick="toggleShuffle(); playPlaylist('${pl.id}')">⇄ Перемешать</button>
                <button type="button" class="frosted-pill-btn" onclick="nextTrack()">◎ Радио</button>
                <button type="button" class="frosted-pill-btn" onclick="toggleUpdateToast(true)">⬇ Скачать</button>
              </div>
            </div>
          </div>
          ${renderTrackRows(tracks)}
        `;
        return;
      }

      if (state.view === "artist") {
        const artistTracks = filterTracks(TRACKS.filter(t => t.artist.toLowerCase().includes(state.selectedArtist.toLowerCase())));
        const heroCover = (artistTracks[0] && artistTracks[0].cover) || "ctsv";
        host.innerHTML = `
          <div class="detail-hero">
            <div class="detail-cover">${coverSvg(heroCover)}</div>
            <div class="detail-meta">
              <div class="detail-kicker">исполнитель</div>
              <h1 class="detail-title">${state.selectedArtist}</h1>
              <div class="detail-sub">256 тыс. подписчиков · Популярные треки и подборки</div>
              <div class="detail-actions">
                <button type="button" class="cta-white-pill" onclick="selectTrack('${(artistTracks[0] || TRACKS[1]).id}')">▶ Воспроизвести</button>
                <button type="button" class="frosted-pill-btn" onclick="toggleShuffle()">⇄ Перемешать</button>
                <button type="button" class="frosted-pill-btn" onclick="nextTrack()">◎ Радио</button>
              </div>
            </div>
          </div>
          <div class="section-header">
            <h2 class="section-heading">Популярные треки</h2>
          </div>
          ${renderTrackRows(artistTracks.length ? artistTracks : TRACKS.slice(0, 4))}
        `;
        return;
      }

      if (state.view === "settings") {
        const rows = {
          playback: [
            { key: "autoplay", title: "Автовоспроизведение", desc: "Автоматически подбирать похожие треки после завершения очереди." },
            { key: "smartShuffle", title: "Smart Shuffle", desc: "Добавлять свежие рекомендации между сохранёнными треками." },
            { key: "gapless", title: "Gapless playback", desc: "Воспроизведение альбомов и миксов без пауз между дорожками." },
            { key: "crossfade", title: "Плавный переход между треками", desc: "Кроссфейд при переключении следующей композиции." }
          ],
          lyrics: [
            { key: "syncedLyrics", title: "Синхронизированный текст песен", desc: "Подсвечивать текущую строку во время воспроизведения." }
          ],
          appearance: [
            { key: "ambientBg", title: "Фоновая подсветка цветом обложки", desc: "Адаптивный градиент всего окна в тон текущей обложки." }
          ],
          network: [
            { key: "dpiBypass", title: "Встроенный обход блокировок (DPI & TLS фрагментация)", desc: "Стабильная загрузка потоков YouTube Music и Google Video без VPN." },
            { key: "autoFailover", title: "Автоматический подбор рабочего зеркала", desc: "Мгновенный failover между узлами потокового воспроизведения." }
          ],
          about: [
            { key: "autoUpdate", title: "Автообновление с GitHub Releases", desc: "Проверять свежие релизы Aurora и применять обновление без остановки музыки." }
          ]
        };
        const activeRows = rows[state.settingsCat] || rows.playback;
        host.innerHTML = `
          <h1 class="settings-title-main">Настройки</h1>
          <div class="settings-shell">
            <div class="settings-nav">
              ${SETTINGS_CATS.map(c => `
                <button type="button" class="settings-cat-btn ${state.settingsCat === c.id ? "active" : ""}" onclick="state.settingsCat='${c.id}'; renderView()">${c.label}</button>
              `).join("")}
            </div>
            <div>
              <div class="settings-group-title">${(SETTINGS_CATS.find(c => c.id === state.settingsCat) || SETTINGS_CATS[0]).label}</div>
              <div class="settings-card">
                ${activeRows.map(r => `
                  <div class="setting-row">
                    <div>
                      <div class="setting-label">${r.title}</div>
                      <div class="setting-desc">${r.desc}</div>
                    </div>
                    <button type="button" class="toggle-switch ${state.toggles[r.key] ? "on" : ""}" onclick="toggleSetting('${r.key}')" aria-pressed="${!!state.toggles[r.key]}" aria-label="${r.title}">
                      <span class="toggle-knob"></span>
                    </button>
                  </div>
                `).join("")}
              </div>
              <div style="display:flex;align-items:center;gap:10px;">
                <button type="button" class="cta-white-pill" onclick="switchView('home')">Сохранить и вернуться</button>
                <button type="button" class="frosted-pill-btn" onclick="toggleUpdateToast(true)">Проверить обновления</button>
              </div>
            </div>
          </div>
        `;
      }
    }

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        closeNowPlaying();
        toggleCompactCover(false);
      }
    });

    setActiveNav();
    syncPlayerBar();
    renderView();
  </script>
</body>
</html>
"""


class PreviewHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/status":
            body = json.dumps({
                "status": "ok",
                "player_file": PLAYER_FILE.name,
                "exists": PLAYER_FILE.exists(),
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path in ("/api/app-icon.png", "/favicon.ico"):
            icon_bytes = _load_embedded_icon_bytes()
            if icon_bytes:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(icon_bytes)))
                self.end_headers()
                self.wfile.write(icon_bytes)
                return

        body = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", 3000), PreviewHandler)
    print("Aurora interactive preview server running on http://0.0.0.0:3000", flush=True)
    server.serve_forever()
