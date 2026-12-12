#include "assignment1/algorithm.h"

#include <cstdlib>
#include <iostream>

namespace assignment1 {

// Reads the seed from the environment variable MIS_SEED (default: 1).
std::uint32_t read_seed() {
  std::uint32_t seed = 1;

  const char* value = std::getenv("MIS_SEED");

  if (value != nullptr) {
    seed = static_cast<std::uint32_t>(std::strtoul(value, nullptr, 10));
  }

  std::cout << "  MIS seed: " << seed << "\n";

  return seed;
}

std::uint32_t base_seed() {
  // Initialized exactly once, by the first vertex that needs it.
  static const std::uint32_t seed = read_seed();

  return seed;
}

size_t message_bits(const Message& message, size_t n) {
  switch (message.type) {
    case MessageType::PRIORITY:
      // One type bit and the transmitted bits of the random number.
      return 1 + priority_bits(n);

    case MessageType::JOINED_MIS:
      // One type bit.
      return 1;
  }

  return 0;
}

} 