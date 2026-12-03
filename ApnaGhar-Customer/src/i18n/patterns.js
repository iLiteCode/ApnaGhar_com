// Interface strings that embed a value which must NOT be translated (a city, a name, a count...).
// `key` is the dictionary entry (in values.json) holding the translated template with {1}, {2} placeholders.
const patterns = [
  { re: /^(\d+(?:\.\d+)?\+? (?:BHK|RK)) (.+)$/, key: "{1} {2}", need: [2] },
  { re: /^(\d+) features and facilities available (in this project|with this property)\.?$/, key: "{1} features and facilities available {2}." },
  { re: /^\+(\d+) More$/, key: "+{1} More" },
  { re: /^(\d+(?:\.\d+)?\+? (?:BHK|RK)) (.+?) for (Rent|Sale|Sell) in (.+)$/, key: "{1} {2} for {3} in {4}" },
  { re: /^(.+?) for (Rent|Sale|Sell) in (.+)$/, key: "{1} for {2} in {3}" },
  { re: /^Properties in (.+)$/, key: "Properties in {1}" },
  { re: /^Property in (.+)$/, key: "Property in {1}" },
  { re: /^Posted by (.+)$/, key: "Posted by {1}" },
  { re: /^Welcome back, (.+?)!?$/, key: "Welcome back, {1}!" },
  { re: /^(.+) km from you$/, key: "{1} km from you" },
  { re: /^View All Amenities \((\d+)\)$/, key: "View All Amenities ({1})" },
  { re: /^Showing (\d+)\s*[-–]\s*(\d+) of (\d+) (?:Results|results)$/, key: "Showing {1}–{2} of {3} results" },
];
export default patterns;
