const search = document.querySelector("#guide-search");
const searchInput = document.querySelector("#search-input");
const status = document.querySelector("#search-status");
const guides = [...document.querySelectorAll("#guides > li")].map((element) => ({
  element,
  text: element.textContent.toLowerCase(),
}));

function filterGuides() {
  const terms = searchInput.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  let count = 0;

  for (const { element, text } of guides) {
    const matches = terms.every((term) => text.includes(term));
    element.hidden = !matches;
    count += Number(matches);
  }

  status.textContent = count === 0 ? "No matching guides." : `${count} ${count === 1 ? "guide" : "guides"}`;
}

searchInput.addEventListener("input", filterGuides);
filterGuides();
search.hidden = false;
