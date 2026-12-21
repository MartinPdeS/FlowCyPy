#include <algorithm>
#include <cmath>
#include <functional>
#include <limits>
#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <queue>
#include <stdexcept>
#include <vector>

namespace py = pybind11;

namespace {
using Index = py::ssize_t;
template <typename T> using Array = py::array_t<T, py::array::c_style | py::array::forcecast>;

// Sparse shortest augmenting paths. A private dummy per peak costs more
// than every real edge in a matching combined, so cardinality comes first.
py::array_t<Index> match(const Array<Index> &offsets, const Array<Index> &events, const Array<double> &errors, Index event_count) {
    auto start = offsets.unchecked<1>();
    auto candidate = events.unchecked<1>();
    auto cost = errors.unchecked<1>();

    if (start.size() < 1 || start(0) != 0 || start(start.size() - 1) != candidate.size() || candidate.size() != cost.size())
        throw std::invalid_argument("Invalid candidate offsets or costs.");

    const Index rows = start.size() - 1;

    if (event_count < 0 || event_count > std::numeric_limits<Index>::max() - rows)
        throw std::invalid_argument("Invalid event count.");

    for (Index i = 0; i < rows; ++i)
        if (start(i) > start(i + 1))
            throw std::invalid_argument("Offsets must be nondecreasing.");

    for (Index k = 0; k < cost.size(); ++k)
        if (candidate(k) < 0 || candidate(k) >= event_count || !std::isfinite(cost(k)) || cost(k) < 0 || cost(k) > 2)
            throw std::invalid_argument("Invalid event index or normalized timing error.");

    py::array_t<Index> output(rows);
    auto assignment = output.mutable_unchecked<1>();
    const Index columns = event_count + rows;
    const double infinity = std::numeric_limits<double>::infinity();
    std::vector<double> distance(columns, infinity), row_price(rows), column_price(columns);
    std::vector<Index> owner(columns, -1), parent(columns), touched, settled;
    using Entry = std::pair<double, Index>;

    for (Index root = 0; root < rows; ++root) {
        std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> queue;
        Index row = root;
        double path = 0;
        assignment(root) = -1;

        while (true) {
            for (Index k = start(row); k <= start(row + 1); ++k) {
                const bool dummy = k == start(row + 1);
                const Index column = dummy ? event_count + row : candidate(k);
                const double weight = dummy ? 2.0 * rows + 1 : cost(k);
                const double reduced = std::max(0.0, weight - row_price[row] - column_price[column]);

                if (path + reduced < distance[column]) {
                    if (distance[column] == infinity)
                        touched.push_back(column);

                    distance[column] = path + reduced;
                    parent[column] = row;
                    queue.emplace(distance[column], column);
                }
            }

            while (!queue.empty() && queue.top().first != distance[queue.top().second])
                queue.pop();

            if (queue.empty())
                throw std::logic_error("No augmenting path to private dummy.");

            auto [length, column] = queue.top();
            queue.pop();
            path = length;
            row = owner[column];

            if (row < 0) {
                row_price[root] += path;

                for (auto visited : settled) {
                    const double delta = path - distance[visited];
                    row_price[owner[visited]] += delta;
                    column_price[visited] -= delta;
                }

                while (column >= 0) {
                    const Index predecessor = parent[column];
                    owner[column] = predecessor;
                    std::swap(assignment(predecessor), column);
                }

                break;
            }

            settled.push_back(column);
        }

        for (auto column : touched)
            distance[column] = infinity;

        touched.clear();
        settled.clear();
    }

    for (Index i = 0; i < rows; ++i)
        if (assignment(i) >= event_count)
            assignment(i) = -1;

    return output;
}

py::array_t<double> bilinear(const Array<double> &horizontal, const Array<double> &vertical, const Array<double> &values, const Array<double> &points) {
    auto data = values.unchecked<3>();
    auto query = points.unchecked<2>();

    if (horizontal.ndim() != 1 || vertical.ndim() != 1 || data.shape(0) != horizontal.size() || data.shape(1) != vertical.size() || query.shape(1) != 2)
        throw std::invalid_argument("Incompatible response grid shapes.");

    for (const auto *axis : {&horizontal, &vertical}) {
        if (axis->size() < 2 || !std::isfinite(axis->at(0)))
            throw std::invalid_argument("Expected at least two finite grid nodes.");

        for (Index i = 1; i < axis->size(); ++i)
            if (!std::isfinite(axis->at(i)) || axis->at(i) <= axis->at(i - 1))
                throw std::invalid_argument("Grid nodes must increase.");
    }

    py::array_t<double> output({query.shape(0), data.shape(2)});
    auto result = output.mutable_unchecked<2>();

    for (Index row = 0; row < query.shape(0); ++row) {
        Index cell[2];
        double fraction[2];

        for (Index d = 0; d < 2; ++d) {
            const auto &axis = d == 0 ? horizontal : vertical;
            const double x = query(row, d);

            if (!(x >= axis.at(0) && x <= axis.at(axis.size() - 1)))
                throw std::invalid_argument("Query outside response grid.");

            cell[d] = std::upper_bound(axis.data(), axis.data() + axis.size() - 1, x) - axis.data() - 1;
            fraction[d] = (x - axis.at(cell[d])) / (axis.at(cell[d] + 1) - axis.at(cell[d]));
        }

        const auto [i, j] = cell;
        const auto [u, v] = fraction;

        for (Index channel = 0; channel < data.shape(2); ++channel) {
            const double lower = (1 - u) * data(i, j, channel) + u * data(i + 1, j, channel);
            const double upper = (1 - u) * data(i, j + 1, channel) + u * data(i + 1, j + 1, channel);
            result(row, channel) = (1 - v) * lower + v * upper;
        }
    }

    return output;
}

py::array_t<double> gaussian_sum(const Array<double> &samples, const Array<double> &positions, const Array<double> &weights) {
    auto data = samples.unchecked<2>();
    auto points = positions.unchecked<2>();
    auto mass = weights.unchecked<1>();

    if (data.shape(0) < 1 || data.shape(0) > 2 || data.shape(0) != points.shape(0) || data.shape(1) != mass.size())
        throw std::invalid_argument("Expected aligned one- or two-dimensional samples and weights.");

    py::array_t<double> output(points.shape(1));
    auto result = output.mutable_unchecked<1>();

    for (Index i = 0; i < points.shape(1); ++i) {
        double sum = 0;

        for (Index j = 0; j < data.shape(1); ++j) {
            const double x = data(0, j) - points(0, i);
            const double y = data.shape(0) == 2 ? data(1, j) - points(1, i) : 0;
            sum += mass(j) * std::exp(-0.5 * (x * x + y * y));
        }

        result(i) = sum;
    }

    return output;
}
} // namespace

void bind_numerics(py::module_ &module) {
    module.def("_match", &match, "Assign candidate events to peaks at minimum timing error, with -1 for unmatched peaks.");
    module.def("_bilinear", &bilinear, "Interpolate a rectangular multichannel grid at pairs of coordinates.");
    module.def("_gaussian_sum", &gaussian_sum, "Sum weighted unit Gaussian kernels at whitened coordinates.");
}
