/** Sonora's own colours, for pages that don't belong to one book. */
export const HOUSE = {
  room: '#1E3AD7', ring: '#6E85F7', text: '#FFFFFF', spark: '#FFC83D',
  waves: [[3, 0.6, 0.9], [5, 2.1, 0.5], [2, 4.2, 0.8], [7, 1.3, 0.3], [4, 5.4, 0.5]],
}

function light(colour) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const part = parseInt(colour.slice(i, i + 2), 16) / 255
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** CSS variables that dress a part of the page in a book's colours. */
export function dress(look) {
  const dark = light(look.room) < 0.18
  return {
    '--room': look.room,
    '--ring': look.ring,
    '--on-room': look.text,
    '--spark': look.spark,
    '--on-spark': light(look.spark) > 0.3 ? '#17130a' : '#ffffff',
    // For text and controls on white, where a light room colour would be unreadable.
    '--accent': dark ? look.room : look.text,
  }
}

/** The same for the dark player, where a dark highlight would disappear. */
export function dressPlayer(look) {
  return light(look.spark) > 0.2 ? dress(look) : { ...dress(look), '--spark': look.room, '--on-spark': look.text }
}
