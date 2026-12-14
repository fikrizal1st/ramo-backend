function parseKeyLengthValue(input) {
  const result = {};
  let i = 0;
  while (i < input.length - 4) { // -4 to avoid trailing CRC or incomplete pairs
    const key = input.substr(i, 2);
    const len = parseInt(input.substr(i + 2, 2), 10);
    const value = input.substr(i + 4, len);
    result[key] = value;
    i += 4 + len;
  }
  return result;
}

// Example usage:
const inputString = "00020101021226670015ID.SINGAPAY.WWW011893607839041226002402152886470263049170303UME51440014ID.CO.QRIS.WWW0215ID10190009990060303UME6221051017389001790703C0153033605405110005502035702306015JAKARTA SELATAN520458125914PAYCRED_ACQ_015802ID610458126304423E";
const parsed = parseKeyLengthValue(inputString);
console.log(parsed);