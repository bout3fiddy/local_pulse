/**
 * Standalone hover effect implementation (no ES6 modules)
 * All code in one file for maximum compatibility
 * 
 * Features:
 * - Character-by-character animation with random substitution
 * - Adaptive animation speed based on text length
 * - Skips animation for long text (>100 characters) to avoid annoying effects on paragraphs
 * - Uses GSAP and SplitType for smooth animations
 */

(function() {
    'use strict';
    
    console.log('🚀 Hover effect script loading...');
    
    // Check dependencies
    if (typeof gsap === 'undefined') {
        console.error('❌ GSAP not loaded!');
        return;
    }
    if (typeof SplitType === 'undefined') {
        console.error('❌ SplitType not loaded!');
        return;
    }
    
    console.log('✅ Dependencies loaded (GSAP & SplitType)');
    
    // Character pool for random substitution
    const lettersAndSymbols = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z', '!', '@', '#', '$', '%', '^', '&', '*', '-', '_', '+', '=', ';', ':', '<', '>', ','];
    
    // Color palette
    const randomColors = ['#59c2ff', '#95e6cb', '#ffcb6b', '#8bd49c'];
    
    /**
     * Text Animator class
     */
    class TextAnimator {
        constructor(textElement) {
            if (!textElement) {
                throw new Error('Invalid text element provided.');
            }
            
            this.textElement = textElement;
            this.originalChars = [];
            this.originalColors = [];
            this.splitText();
        }
        
        splitText() {
            // Split text using SplitType
            this.splitter = new SplitType(this.textElement, {
                types: 'words, chars'
            });
            
            // Save original state
            const chars = this.splitter.chars || [];
            this.originalChars = chars.map(char => char.innerHTML);
            this.originalColors = chars.map(char => window.getComputedStyle(char).color);
        }
        
        animate() {
            // Reset any ongoing animations
            this.reset();
            
            const chars = this.splitter.chars || [];
            const charCount = chars.length;
            
            // Adaptive settings based on text length
            let repeatCount, charDelay, repeatDelay;
            
            if (charCount < 20) {
                // Short text (titles): full effect
                repeatCount = 3;
                charDelay = 0.08;
                repeatDelay = 0.1;
            } else if (charCount < 100) {
                // Medium text: reduced effect
                repeatCount = 2;
                charDelay = 0.04;
                repeatDelay = 0.05;
            } else if (charCount < 300) {
                // Long text (descriptions): minimal effect
                repeatCount = 1;
                charDelay = 0.02;
                repeatDelay = 0.03;
            } else {
                // Very long text: ultra fast
                repeatCount = 1;
                charDelay = 0.01;
                repeatDelay = 0.01;
            }
            
            chars.forEach((char, position) => {
                const initialHTML = char.innerHTML;
                const initialColor = window.getComputedStyle(char).color;
                
                gsap.timeline().fromTo(char, 
                    {
                        opacity: 0,
                        transformOrigin: '50% 0%'
                    },
                    {
                        duration: 0.02,
                        ease: 'none',
                        onComplete: () => gsap.set(char, { 
                            innerHTML: initialHTML, 
                            color: initialColor, 
                            delay: 0.02 
                        }),
                        repeat: repeatCount,
                        repeatRefresh: true,
                        repeatDelay: repeatDelay,
                        delay: position * charDelay,
                        innerHTML: () => {
                            const randomChar = lettersAndSymbols[Math.floor(Math.random() * lettersAndSymbols.length)];
                            const randomColor = randomColors[Math.floor(Math.random() * randomColors.length)];
                            gsap.set(char, { color: randomColor });
                            return randomChar;
                        },
                        opacity: 1
                    }
                );
            });
        }
        
        reset() {
            const chars = this.splitter.chars || [];
            chars.forEach((char, index) => {
                gsap.killTweensOf(char);
                char.innerHTML = this.originalChars[index];
                char.style.color = this.originalColors[index];
            });
        }
    }
    
    /**
     * Check if text is too long for animation (short paragraph or above)
     * @param {HTMLElement} element - Element to check
     * @returns {boolean} - True if text is short enough to animate
     */
    function shouldAnimateText(element) {
        const text = element.textContent || '';
        const trimmedText = text.trim();
        
        // Count words (split by whitespace and filter out empty strings)
        const words = trimmedText.split(/\s+/).filter(word => word.length > 0);
        const wordCount = words.length;
        
        // Skip animation for text with 10 or more words (long paragraphs)
        // Also skip if character count exceeds 100 (backup check)
        const charCount = trimmedText.length;
        
        return wordCount < 10 && charCount <= 100;
    }
    
    /**
     * Initialize hover effects
     */
    function init() {
        try {
            console.log('🎯 Initializing hover effects...');
            
            // Find all hover groups
            const hoverGroups = document.querySelectorAll('.hover-group');
            console.log(`   Found ${hoverGroups.length} hover groups`);
            
            hoverGroups.forEach(group => {
                const targets = Array.from(group.querySelectorAll('.hover-effect'))
                    .filter(shouldAnimateText);
                const animators = targets.map(target => new TextAnimator(target));
                
                group.addEventListener('mouseenter', () => {
                    animators.forEach(animator => animator.animate());
                });
            });
            
            // Find standalone hover effects
            const standaloneEffects = document.querySelectorAll('.hover-effect:not(.hover-group .hover-effect)');
            console.log(`   Found ${standaloneEffects.length} standalone effects`);
            
            // Cooldown tracking for hero title (1 minute = 60000ms)
            const heroTitleCooldown = 60000; // 1 minute in milliseconds
            let heroTitleLastAnimated = 0;
            
            standaloneEffects.forEach(element => {
                if (!shouldAnimateText(element)) {
                    return; // Skip long text elements
                }
                const animator = new TextAnimator(element);
                
                // Check if this is the hero title
                const isHeroTitle = element.classList.contains('hero-title');
                
                element.addEventListener('mouseenter', () => {
                    // Apply cooldown only to hero title
                    if (isHeroTitle) {
                        const now = Date.now();
                        const timeSinceLastAnimation = now - heroTitleLastAnimated;
                        
                        if (timeSinceLastAnimation < heroTitleCooldown) {
                            // Still in cooldown, skip animation
                            return;
                        }
                        
                        // Update last animation time
                        heroTitleLastAnimated = now;
                    }
                    
                    animator.animate();
                });
            });
            
            console.log('✅ Hover effects initialized successfully!');
        } catch (error) {
            console.error('❌ Error initializing hover effects:', error);
        }
    }
    
    // Initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    
})();

