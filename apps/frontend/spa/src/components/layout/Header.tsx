import { A } from '@solidjs/router';

function Header() {
  return (
    <header class="terminal-header">
      <div class="header-statusbar">
        <A href="/" class="status-block block-dark">
          <span class="block-label">LOCAL</span>
          <span class="block-value text-accent-cyan">PULSE</span>
        </A>
        
        <A href="/" class="status-block block-nav">
          <span class="block-value">EVENTS</span>
        </A>
        <A href="/timeline" class="status-block block-nav">
          <span class="block-value">TIMELINE</span>
        </A>
        <A href="/about" class="status-block block-nav">
          <span class="block-value">ABOUT</span>
        </A>
        
        <div class="status-block-spacer" />
        
        <button type="button" class="status-block block-auth">
          <span class="block-icon">👤</span>
          <span class="block-value">LOGIN</span>
        </button>
      </div>
    </header>
  );
}

export default Header;
