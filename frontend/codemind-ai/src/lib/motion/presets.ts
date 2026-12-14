export const easePremium = [0.22, 1, 0.36, 1] as const;

export const glowPulse = {
  animate: {
    opacity: [0.35, 0.55, 0.35],
    scale: [1, 1.02, 1],
  },
  transition: {
    duration: 6,
    repeat: Infinity,
    ease: "easeInOut" as const,
  },
};
