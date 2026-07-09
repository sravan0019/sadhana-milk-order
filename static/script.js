// Today's Date
document.getElementById("date").innerHTML =
new Date().toLocaleDateString();

// Load Products from Database
fetch("/get_products")
.then(res => res.json())
.then(products => {

    let html = "";

    products.forEach(product => {

        html += `
        <div class="item row mb-3 align-items-center">

            <div class="col-5">
                <label class="fw-bold">${product.product_name}</label>
            </div>

            <div class="col-7">
                <input
                    type="number"
                    min="0"
                    value="0"
                    class="form-control"
                    data-id="${product.id}"
                    placeholder="${product.unit}">
            </div>

        </div>
        `;

    });

    document.getElementById("items").innerHTML = html;

});


// Save Order
document.getElementById("saveBtn").addEventListener("click", () => {

    let order = {
        date: new Date().toISOString().split("T")[0],
        items: {}
    };

    document.querySelectorAll(".item").forEach(item => {

        const name = item.querySelector("label").innerText;
        const qty = item.querySelector("input").value || 0;

        order.items[name] = qty;

    });

    fetch("/save", {

        method: "POST",

        headers: {
            "Content-Type": "application/json"
        },

        body: JSON.stringify(order)

    })
    .then(res => res.json())
    .then(data => {

        alert(data.message);

        if (data.success) {
            location.reload();
        }

    });

});