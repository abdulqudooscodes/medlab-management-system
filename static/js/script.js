/* =========================================
   MEDLAB - MAIN JAVASCRIPT
========================================= */


/* =========================================
   PART 19 - DYNAMIC STATUS REMARKS
========================================= */

document.addEventListener("DOMContentLoaded", function () {

    const statusSelect = document.getElementById("new_status");
    const remarksField = document.getElementById("status_remarks");
    const remarksHint = document.getElementById("remarks_hint");

    if (statusSelect && remarksField && remarksHint) {

        function updateRemarksField() {

            const selectedStatus = statusSelect.value;

            remarksField.required = false;

            if (selectedStatus === "Rejected") {

                remarksField.placeholder =
                    "Enter the reason for rejecting this sample...";

                remarksHint.textContent =
                    "A rejection reason is mandatory (minimum 5 characters).";

                remarksField.required = true;

            } else if (selectedStatus === "Cancelled") {

                remarksField.placeholder =
                    "Enter the reason for cancelling this sample...";

                remarksHint.textContent =
                    "A cancellation reason is mandatory (minimum 5 characters).";

                remarksField.required = true;

            } else if (selectedStatus === "Delivered") {

                remarksField.placeholder =
                    "Enter delivery details or remarks...";

                remarksHint.textContent =
                    "Add delivery information if required.";

            } else {

                remarksField.placeholder =
                    "Enter remarks about this status update...";

                remarksHint.textContent =
                    "Add any additional information about this status update.";

            }

        }

        statusSelect.addEventListener("change", updateRemarksField);

        updateRemarksField();

    }

});


/* =========================================
   PART 25 - SAMPLE SEARCH & STATUS FILTER
========================================= */

document.addEventListener("DOMContentLoaded", function () {

    const searchInput = document.getElementById("sampleSearch");
    const statusFilter = document.getElementById("statusFilter");

    const sampleRows = document.querySelectorAll(".sample-row");

    const noMatchingSamples =
        document.getElementById("noMatchingSamples");

    const visibleSampleCount =
        document.getElementById("visibleSampleCount");

    /* PART 30 - CLEAR FILTER BUTTON */

    const clearFiltersButton =
        document.getElementById("clearTrackingFilters");


    if (!searchInput || !statusFilter) {
        return;
    }


    function filterSamples() {

        const searchValue =
            searchInput.value.toLowerCase().trim();

        const selectedStatus =
            statusFilter.value.toLowerCase();

        let visibleCount = 0;


        sampleRows.forEach(function (row) {

            const searchableText =
                row.dataset.search || "";

            const sampleStatus =
                row.dataset.status || "";


            const matchesSearch =
                searchableText.includes(searchValue);

            const matchesStatus =
                selectedStatus === "" ||
                sampleStatus === selectedStatus;


            if (matchesSearch && matchesStatus) {

                row.style.display = "";

                visibleCount++;

            } else {

                row.style.display = "none";

            }

        });


        /* No Matching Samples Message */

        if (noMatchingSamples) {

            noMatchingSamples.style.display =
                visibleCount === 0 ? "" : "none";

        }


        /* PART 28 - UPDATE RESULTS COUNTER */

        if (visibleSampleCount) {

            visibleSampleCount.textContent = visibleCount;

        }

    }


    /* Search Event */

    searchInput.addEventListener("input", filterSamples);


    /* Status Filter Event */

    statusFilter.addEventListener("change", filterSamples);


    /* PART 30 - CLEAR SEARCH & FILTERS */

    if (clearFiltersButton) {

        clearFiltersButton.addEventListener("click", function () {

            searchInput.value = "";

            statusFilter.value = "";

            filterSamples();

        });

    }


    /* Initialize Counter on Page Load */

    filterSamples();

});


/* =========================================
   PART 29 - TESTING PROGRESS ANIMATION
========================================= */

document.addEventListener("DOMContentLoaded", function () {

    const progressBars = document.querySelectorAll(
        ".sample-progress-fill"
    );

    progressBars.forEach(function (bar) {

        const progress = parseInt(
            bar.dataset.progress || "0",
            10
        );

        bar.style.width = "0%";

        setTimeout(function () {

            bar.style.width = Math.min(
                Math.max(progress, 0),
                100
            ) + "%";

        }, 150);

    });

});

/* =========================================
   PART 31 - RESPONSIVE MOBILE NAVIGATION
========================================= */

document.addEventListener("DOMContentLoaded", function () {

    const toggleButton = document.getElementById("mobileNavToggle");
    const sidebar = document.querySelector(".sidebar");
    const navigation = document.getElementById("sidebarNavigation");

    if (!toggleButton || !sidebar || !navigation) {
        return;
    }

    function closeNavigation() {

        sidebar.classList.remove("is-open");

        toggleButton.setAttribute("aria-expanded", "false");

        toggleButton.setAttribute(
            "aria-label",
            "Open navigation menu"
        );

    }

    function openNavigation() {

        sidebar.classList.add("is-open");

        toggleButton.setAttribute("aria-expanded", "true");

        toggleButton.setAttribute(
            "aria-label",
            "Close navigation menu"
        );

    }

    toggleButton.addEventListener("click", function () {

        const isOpen =
            toggleButton.getAttribute("aria-expanded") === "true";

        if (isOpen) {
            closeNavigation();
        } else {
            openNavigation();
        }

    });

    navigation.querySelectorAll("a").forEach(function (link) {

        link.addEventListener("click", closeNavigation);

    });

    window.addEventListener("resize", function () {

        if (window.innerWidth > 650) {
            closeNavigation();
        }

    });

    document.addEventListener("keydown", function (event) {

        if (event.key === "Escape") {
            closeNavigation();
        }

    });

});