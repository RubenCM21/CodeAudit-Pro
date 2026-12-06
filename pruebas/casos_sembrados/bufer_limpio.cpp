#include <cstddef>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

class Registro {
public:
    explicit Registro(std::string texto) : datos_(std::move(texto)) {}
    const std::string& datos() const { return datos_; }

private:
    std::string datos_;
};

int sumar(const std::vector<int>& valores) {
    int total = 0;
    for (std::size_t i = 0; i < valores.size(); i++) {
        total += valores[i];
    }
    return total;
}

int dividir(int numerador, int divisor) {
    if (divisor == 0) {
        throw std::invalid_argument("divisor no puede ser cero");
    }
    return numerador / divisor;
}

void imprimir() {
    auto registro = std::make_unique<Registro>("hola");
    std::cout << registro->datos() << std::endl;
}
