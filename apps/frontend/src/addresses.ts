/** What a pasted list holds. */
interface PastedList {
  addresses: string[]
  /** The parts that are not an address. */
  wrong: string[]
}

/**
 * Find the addresses in a pasted list.
 *
 * @param text Addresses with spaces, new lines, commas, or semicolons
 * between them.
 * @returns The addresses, and the parts of the text that are not one.
 */
export function readAddresses(text: string): PastedList {
  const parts = text.split(/[\s,;]+/).filter((part) => part !== '')

  return {
    addresses: parts.filter((part) => ADDRESS.test(part)),
    wrong: parts.filter((part) => !ADDRESS.test(part)),
  }
}

/** The broad shape of an address, which the backend checks too. */
const ADDRESS = /^[^@\s]+@[^@\s]+$/
