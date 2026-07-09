// ==========================
// Show Today's Date
// ==========================

document.getElementById("date").innerHTML =
new Date().toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "long",
    year: "numeric"
});

// ==========================
// Load Products
// ==========================

fetch("/get_products")
.then(response => response.json())
.then(products => {

    let html = "";

    products.forEach(product => {

        html += `

        <div class="product-card">

            <div class="product-left">

                <div class="product-icon">
                    🥛
                </div>

                <div>

                    <h5>${product.product_name}</h5>

                    <small>${product.unit}</small>

                </div>

            </div>

            <div class="product-right">

                <input
                    type="number"
                    min="0"
                    value="0"
                    class="form-control quantity-input"
                    placeholder="0">

            </div>

        </div>

        `;

    });

    document.getElementById("items").innerHTML = html;

})
.catch(error => {

    console.log(error);

    alert("Unable to load products.");

});

// ==========================
// Save Order
// ==========================

document.getElementById("saveBtn").addEventListener("click", () => {

    let order = {

        date: new Date().toISOString().split("T")[0],

        items: {}

    };

    let hasQuantity = false;

    document.querySelectorAll(".product-card").forEach(card => {

        const productName = card.querySelector("h5").innerText;

        const quantity = card.querySelector("input").value;

        order.items[productName] = quantity;

        if (Number(quantity) > 0) {
            hasQuantity = true;
        }

    });

    if (!hasQuantity) {

        alert("Please enter at least one quantity.");

        return;

    }

    fetch("/save", {

        method: "POST",

        headers: {

            "Content-Type": "application/json"

        },

        body: JSON.stringify(order)

    })

    .then(response => response.json())

    .then(data => {

        alert(data.message);

        if (data.success) {

            location.reload();

        }

    })

    .catch(error => {

        console.log(error);

        alert("Unable to save order.");

    });

});