/*
 * Assign 'docutils' class to tables so styling and
 * JavaScript behavior is applied.
 *
 * https://github.com/mkdocs-ng/mkdocs/issues/2028
 */

$('div.rst-content table').addClass('docutils');

/*
 * "Copy as Markdown": copy the page's Markdown version, which the llms_txt
 * plugin writes, or open it where the clipboard isn't available.
 */
document.querySelectorAll('[data-copy-markdown]').forEach(function (link) {
    link.addEventListener('click', function (event) {
        if (!navigator.clipboard || !window.fetch) {
            return;
        }
        event.preventDefault();
        var label = link.querySelector('[data-copy-markdown-label]') || link;
        fetch(link.href).then(function (response) {
            if (!response.ok) {
                throw new Error(response.statusText);
            }
            return response.text();
        }).then(function (text) {
            return navigator.clipboard.writeText(text);
        }).then(function () {
            var original = label.textContent;
            label.textContent = link.getAttribute('data-copied');
            setTimeout(function () { label.textContent = original; }, 2000);
        }).catch(function () {
            window.location.href = link.href;
        });
    });
});
