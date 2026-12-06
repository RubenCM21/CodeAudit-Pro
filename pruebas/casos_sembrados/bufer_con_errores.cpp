#include <cstdio>
#include <cstring>
#include <iostream>

using namespace std;

class Registro {
public:
    char* datos;
};

int leer(char* destino, const char* origen) {
    strcpy(destino, origen);
    int total;
    for (int i = 0; i < 10; i++) {
        total += i;
    }
    return total;
    cout << "fin" << endl;
}

void fuga() {
    int* valores = new int[100];
    valores[0] = 1;
}

void mal_borrado() {
    int* lista = new int[10];
    delete lista;
}

void ordenar(int x) {
    if (x > 0);
    {
        cout << "positivo" << endl;
    }
    int y = x / 0;
}
